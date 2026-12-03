"""Project global editable sources into the existing verified DSP pipeline."""
from copy import deepcopy
from dataclasses import asdict
from functools import lru_cache
import io
import json
import zipfile
from pathlib import Path

from utils.multiway_output_channels import processing_source
from utils.multiway_output_migration import encode_asset, decode_asset


@lru_cache(maxsize=24)
def _editing_zip(payload_json, recipe_json, sample_rate, taps):
    payload = json.loads(payload_json)
    payload['config'].update(sample_rate=sample_rate, taps=max(3, taps), band_split_recipe=json.loads(recipe_json))
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('settings/phaseeq_settings.json', json.dumps(payload, ensure_ascii=False))
    return buffer.getvalue()


@lru_cache(maxsize=24)
def _render_eq(payload_json, recipe_json, sample_rate, taps):
    from utils.settings_io import config_from_payload
    from phase_fir_designer.iir import cascade_iir_sos
    from fir_recipe_engine import recipe_from_config, generate_fir_recipe
    payload = json.loads(payload_json)
    config = config_from_payload(payload, overrides=dict(sample_rate=sample_rate, taps=max(3, taps),
                                                       band_split_recipe=json.loads(recipe_json)))
    generated = generate_fir_recipe(recipe_from_config(config))
    from scipy.io import wavfile
    buffer = io.BytesIO()
    wavfile.write(buffer, sample_rate, generated.coefficients)
    return buffer.getvalue(), generated.bypass, generated.target_dc_abs, tuple(asdict(item) for item in config.iir_filters), cascade_iir_sos(config.iir_filters, sample_rate).tolist()


def apply_output_sources(state, rows, sample_rate, band_taps):
    from utils.export_bundle import config_payload_from_project_zip
    from utils.sqlite_repository import canonical_json, content_sha256
    pool = state.get('_output_pool_draft')
    if pool is None:
        return
    from utils.multiway_output_access import require_available_rows
    require_available_rows(rows)
    from utils.multiway_pair_policy import enabled as paired_policy, effective_payload, store_return, transport_payload
    paired = paired_policy(pool)
    routes = {f"{row['group']}:{row['band']}": state['_output_pool_owners'][row['_state_prefix']]['number']
              for row in rows if paired and row.get('group') and row.get('_state_prefix') in state.get('_output_pool_owners', {})}
    common = state.get('_output_pool_link_mode') == 'common'
    # Publish all validated pair returns before rendering either side. A Right
    # return must be visible in Left's first completed frame as well.
    if paired:
        for row in rows:
            owner = state.get('_output_pool_owners', {}).get(row.get('_state_prefix'))
            if owner is None or owner['kind'] == 'shared_sub':
                continue
            working, assignment = row.get('phaseeq_working_session'), row.get('phaseeq_assignment_id')
            current = state.get('_output_pool_outgoing', {}).get(row['channel_id'])
            if not (working and assignment and assignment == current
                    and row.get('phaseeq_status_state') == 'Ready' and Path(working).is_file()):
                continue
            payload = config_payload_from_project_zip(io.BytesIO(Path(working).read_bytes()))
            physical = pool['outputs'][owner['number'] - 1]
            publication = content_sha256([assignment, payload])
            if publication != physical['source'].get('pair_return_signature'):
                store_return(pool, owner['number'], payload, routes, common)
                physical['source']['pair_return_signature'] = publication
    pending_measurements = {}
    for row in rows:
        prefix = row.get('_state_prefix')
        owner = state.get('_output_pool_owners', {}).get(prefix)
        if owner is None:
            continue
        physical = pool['outputs'][owner['number'] - 1]
        source = processing_source(pool['outputs'][owner['owner'] - 1], kind=owner['kind'])
        working = row.get('phaseeq_working_session')
        assignment = row.get('phaseeq_assignment_id')
        current = state.get('_output_pool_outgoing', {}).get(row['channel_id'])
        if assignment and assignment != current:
            for key in ('phaseeq_working_session', 'phaseeq_fir_response', 'phaseeq_iir', 'phaseeq_iir_sos'):
                row.pop(key, None)
            row['phaseeq_status_state'] = 'Pending'
            row['latest_assignment_id'] = current or ''
            working = None
        if working and Path(working).is_file() and row.get('phaseeq_status_state') == 'Ready' and assignment == current:
            # Publication validation precedes this call in the existing receiver.
            payload = config_payload_from_project_zip(io.BytesIO(Path(working).read_bytes()))
            if not paired or owner['kind'] == 'shared_sub':
                source['phaseeq'] = deepcopy(payload)
        for kind in ('additional_fir',):
            cache = state.setdefault('_composite_channel_upload_cache', {})
            cached = cache.get(f'{prefix}:{kind}')
            if cached is not None:
                source['assets'][kind] = encode_asset(cached['name'], cached['data'])
        if physical.get('measurements') is not None:
            pending_measurements[row['channel_id']] = deepcopy(physical['measurements'])
        payload = source.get('phaseeq')
        if paired:
            payload = (transport_payload(payload) if owner['kind'] == 'shared_sub'
                       else effective_payload(pool, owner['number'], routes, common))
        row['output_legacy_firs'] = [decode_asset(asset) for asset in source['assets'].get('legacy_firs', [])]
        if payload is not None:
            taps = int(row.get('output_frame', {}).get('tap_count') or row['output_taps'] or band_taps.get(row['band'], 0) or payload['config']['taps'])
            context = content_sha256([payload, row['phase_alignment_recipe'], sample_rate, taps])
            wav, bypass, dc, definitions, sos = _render_eq(canonical_json(payload), canonical_json(row['phase_alignment_recipe']),
                    sample_rate, taps)
            row['phaseeq_iir'] = list(deepcopy(definitions))
            row['phaseeq_working_session_bytes'] = _editing_zip(canonical_json(payload), canonical_json(row['phase_alignment_recipe']), sample_rate, taps)
            row['phaseeq_iir_sos'] = tuple(tuple(section) for section in sos)
            row.pop('phaseeq_fir_response', None)
            if not bypass:
                row['phaseeq_fir_response'] = dict(filename='common-output-eq.wav', data=wav,
                                                  target_dc_abs=dc, generation=context, tap_count=row['output_taps'])
            # Source editing survives a change of System/Way. It is seeded into
            # the new Assignment, never accepted as a return from the old one.
            seeds = state.setdefault('_output_pool_eq_seeds', {})
            if seeds.get(row['channel_id']) != context:
                state.setdefault('_output_pool_pending_eq', {})[row['channel_id']] = deepcopy(payload)
                seeds[row['channel_id']] = context
    if not state.get('_output_pool_measurements_restored'):
        state['_pending_output_measurement_restore'] = pending_measurements
        state['_output_pool_measurements_restored'] = True


def capture_measurements(state, rows, inputs):
    pool = state.get('_output_pool_draft')
    if pool is None:
        return
    for row in rows:
        number = row.get('output_number')
        if number and row['channel_id'] in inputs:
            pool['outputs'][number - 1]['measurements'] = deepcopy(inputs[row['channel_id']])
        prefix = row.get('_state_prefix')
        owner = state.get('_output_pool_owners', {}).get(prefix)
        if owner and owner['number'] == owner['owner']:
            settings = pool['outputs'][owner['owner'] - 1][owner['kind']]
            settings['auto_alignment_delay'] = float(row.get('auto_alignment_delay_samples', 0.))
            settings['auto_alignment_measurement_delay_samples'] = row.get('auto_alignment_measurement_delay_samples')


def restore_output_assets(state):
    pool = state['_output_pool_draft']
    cache = state.setdefault('_composite_channel_upload_cache', {})
    for prefix, owner in state.get('_output_pool_owners', {}).items():
        source = processing_source(pool['outputs'][owner['owner'] - 1], kind=owner['kind'])
        cache.pop(f'{prefix}:iir', None)
        # Legacy IIR assets remain in storage but never become active inputs.
        for kind in ('additional_fir',):
            key = f'{prefix}:{kind}'
            if kind in source['assets']:
                name, data = decode_asset(source['assets'][kind])
                cache[key] = dict(name=name, data=data)
            else:
                cache.pop(key, None)
