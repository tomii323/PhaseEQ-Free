"""One-way UI projection and owner-bound collection for the global outputs."""
from copy import deepcopy

from utils.multiway_output_channels import effective_output, expand_common, route_key, validate_pool
from utils.multiway_channel_ownership import channel_owner, seed_shared_sub

FIELDS = ('enabled', 'gain', 'polarity', 'delay', 'dc_gain_normalize', 'taps', 'memo',
          'auto_alignment_delay', 'auto_alignment_measurement_delay_samples', 'auto_alignment_allpass')


def load_draft(state, record):
    if '_output_pool_draft' not in state and record is not None:
        state['_output_pool_draft'] = deepcopy(record.payload)
        state['_output_pool_revision'] = record.revision
    return state.get('_output_pool_draft')


def project_channels(state, specs, *, mode, routes, common):
    """Identity is physical; topology-specific names/groups remain separate."""
    from utils.multiway_output_access import require_available_outputs
    require_available_outputs(routes.values())
    pool = state['_output_pool_draft']
    from utils.multiway_pair_policy import link_signature
    context = (state.get('composite_studio_current_system_id', ''), mode,
               state.get('_multiway_channel_editor_owner'),
               tuple(sorted(routes.items())), common, pool.get('sharing_policy'),
               link_signature(pool))
    if state.get('_output_pool_projected') != context:
        state['_output_pool_outgoing'] = {}
        state['_output_pool_eq_seeds'] = {}
        state['_output_pool_pending_eq'] = {}
        for _band, prefix, _group in specs:
            state.pop(f'{prefix}_latest_assignment_id', None)
        state.pop('_output_pool_measurements_restored', None)
        state['_output_pool_projected'] = context
    from utils.multiway_pair_policy import enabled as paired_policy
    paired = paired_policy(pool)
    if common and not paired:
        pool = expand_common(pool, routes)
        state['_output_pool_draft'] = pool
    validate_pool(pool)
    owners = {}
    for band, prefix, group in specs:
        number = routes.get(route_key(group, band))
        if number is None:
            continue
        left_number = routes.get(route_key('Left', band)) if group == 'Right' else number
        resolved = channel_owner(number, group=group, band=band, routes=routes, common=common and not paired)
        if resolved['kind'] == 'shared_sub':
            seed_shared_sub(pool['outputs'][number - 1], common=common)
        output = effective_output(pool, number, common=resolved['kind'] == 'common',
                                  left_number=left_number, kind=resolved['kind'], validated=True)
        from utils.multiway_output_alignment import validate_sections
        validate_sections(output['settings'].get('auto_alignment_allpass', []),
                          state.get('settings', {}).get(mode, {}).get('fs', 96000))
        for field in FIELDS:
            state[f'{prefix}_{field}'] = deepcopy(output['settings'].get(field, []))
        state[f'{prefix}_output_number'] = number
        state[f'{prefix}_channel_id'] = output['output_id']
        state[f'{prefix}_speaker_package_id'] = output['source'].get('speaker_package_id', '')
        owners[prefix] = resolved
    state['_output_pool_owners'] = owners
    from utils.sqlite_repository import canonical_json, content_sha256
    state['_output_pool_binding_context'] = content_sha256(canonical_json(context))
    state['_multiway_channel_editor_owner'] = (*state['_multiway_channel_editor_owner'], context)


def collect_changes(state, updates):
    pool = state.get('_output_pool_draft')
    if pool is None:
        return
    candidate = deepcopy(pool)
    changed = False
    for prefix, owner in state.get('_output_pool_owners', {}).items():
        for field in FIELDS:
            key = f'{prefix}_{field}'
            if key in updates:
                candidate['outputs'][owner['owner'] - 1][owner['kind']][field] = updates[key]
                changed = True
    if changed:
        from utils.multiway_output_channels import validate_pool
        validate_pool(candidate)
        state['_output_pool_draft'] = candidate
        # Keep aliases synchronized before the grid accepts the new projection.
        for prefix, owner in state.get('_output_pool_owners', {}).items():
            settings = candidate['outputs'][owner['owner'] - 1][owner['kind']]
            for field in FIELDS:
                state[f'{prefix}_{field}'] = deepcopy(settings.get(field, []))


def capture_upload(state, prefix, kind):
    owner = state.get('_output_pool_owners', {}).get(prefix)
    if owner is None:
        return
    from utils.multiway_output_migration import encode_asset
    from utils.multiway_output_channels import processing_source
    output = state['_output_pool_draft']['outputs'][owner['owner'] - 1]
    assets = processing_source(output, kind=owner['kind'])['assets']
    upload = state.get('_composite_channel_upload_cache', {}).get(f'{prefix}:{kind}')
    if upload is None:
        assets.pop(kind, None)
    else:
        assets[kind] = encode_asset(upload['name'], upload['data'])


def commit_link_mode(state, key='_output_pool_link_mode'):
    """Discard an event invalidated by restoration instead of applying stale state."""
    if key not in state:
        return False
    value = state[key]
    if value not in ('common', 'independent'):
        raise ValueError('Unsupported output link mode')
    state['settings'] = dict(state.get('settings', {}), output_link_mode=value, output_layout='Stereo')
    state.pop('_output_pool_projected', None)
    return True


def output_frames(state, mode, conf, split_firs):
    """Resolve frames from output-owned taps through the existing FIR policy."""
    from crossover_engine.bank import MODE_BANDS
    from composite_engine.multiway_studio.processing.fir_state import resolve_band_fir_states, plan_acoustic_target_taps
    bands = MODE_BANDS[mode]
    methods = conf.get('crossover_methods', ())
    targets = conf.get('boundary_acoustic_targets', ())
    effective = ['Through' if i < len(targets) and targets[i] else method for i, method in enumerate(methods)]
    frames = {}
    resolved_by_setting = {}
    for prefix, owner in state.get('_output_pool_owners', {}).items():
        taps = {band:0 for band in bands}
        taps[owner['band']] = int(state[f'{prefix}_taps'])
        key = (owner['band'], taps[owner['band']])
        if key in resolved_by_setting:
            frames[prefix] = dict(resolved_by_setting[key])
            continue
        automatic = plan_acoustic_target_taps(bands, methods, targets, conf.get('cross_freqs', ()), taps,
            sample_rate_hz=int(conf.get('fs', 96000)), crossover_overlaps_oct=conf.get('boundary_overlaps_oct', ()))
        resolved = resolve_band_fir_states(bands, effective, taps,
            fir_output_enabled=bool(conf.get('fir_output_enabled', False)),
            split_firs=split_firs, automatic_taps=automatic)
        frames[prefix] = resolved[owner['band']].to_dict()
        resolved_by_setting[key] = frames[prefix]
    return frames
