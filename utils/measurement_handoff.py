"""Snapshot reconstruction at the legacy measurement handoff boundary."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sqlite3

from utils.measurement_payloads import (
    SPEAKER_INPUT_BUNDLE_KIND, speaker_input_from_measurement_payload,
    speaker_calibration_state_from_measurement_payload,
    timing_provenance_from_measurement_payload,
)
from utils.settings_io import speaker_response_payload

CALIBRATION_STATES = {'raw', 'legacy_calibrated', 'measurement_calibrated',
                      'measurement_calibration_unknown'}
METADATA = ('brand', 'model', 'measurement_date', 'distance', 'angle', 'microphone',
            'location', 'channel', 'position_name', 'system_state', 'note')


def preserve_handoff_context(payload, item):
    """Keep an explicit calibration decision even when a bundle already exists."""
    result = deepcopy(payload)
    state = item.get('calibration_state')
    if state is not None:
        if state not in CALIBRATION_STATES:
            raise ValueError('測定入力の校正状態が不正です。')
        derived = speaker_calibration_state_from_measurement_payload(result)
        if state == 'raw' and derived != 'raw':
            raise ValueError('測定入力の校正状態が保存内容と一致しません。')
        result['input_calibration_state'] = state
    if item.get('timing_provenance') is not None:
        result['timing_provenance'] = deepcopy(item['timing_provenance'])
    return result


def read_saved_measurement(path, identifier):
    """Read existing tables without migrations, creation or schema writes."""
    if not identifier or path is None or not Path(path).is_file():
        return None
    with sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True) as db:
        db.row_factory = sqlite3.Row
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='speaker_measurements'").fetchone():
            return None
        row = db.execute('SELECT * FROM speaker_measurements WHERE id=?', (identifier,)).fetchone()
        if row is None:
            return None
        result = dict(row)
        result['payload'] = json.loads(result['response_json'])
        return result


def input_impulse(payload):
    """Validate the embedded calibrated input IR independently of its response."""
    import numpy as np
    value = payload.get('input_impulse')
    if value is None:
        return None
    if not isinstance(value, dict) or type(value.get('sample_rate')) is not int or value['sample_rate'] <= 0:
        raise ValueError('測定入力のIRサンプル周波数が不正です。')
    samples = np.asarray(value.get('samples'), dtype=float)
    if samples.ndim != 1 or len(samples) < 2 or not np.all(np.isfinite(samples)):
        raise ValueError('測定入力のIR配列が不正です。')
    return samples.copy(), value['sample_rate']


def legacy_measurement_input(payload, row, assignment_id, date, *, measurement_db=None):
    """Use ZIP ownership; enrich only an exact ID/response/calibration match."""
    io, ui = payload['io'], payload.get('ui', {})
    raw = io['speaker_response_raw']
    state = io.get('speaker_calibration_state', 'raw')
    current = ui.get('current_speaker_measurement') or {}
    saved = read_saved_measurement(measurement_db, current.get('id'))
    bundle, metadata, notes = deepcopy(raw), {}, []
    if current.get('id') and saved is None:
        notes.append('参照する測定DBがないため、作業ZIP内の入力情報を復帰します。')
    if saved:
        response = speaker_input_from_measurement_payload(saved['payload'])
        saved_state = speaker_calibration_state_from_measurement_payload(saved['payload'])
        if response is None or speaker_response_payload(response) != raw or saved_state != state:
            notes.append('測定DBが作業ZIPと一致しないため、DBの付加情報は使用せず作業ZIPの原入力を復帰します。')
        else:
            bundle = deepcopy(saved['payload'])
            metadata = {key: saved.get(key, '') for key in METADATA}
            if bundle.get('measurement_session', {}).get('original'):
                bundle['measurement_original'] = snapshot_original(measurement_db, current['id'])
    # Separate near-field references belong to this ZIP, not to the last open DB entry.
    for ref, key in (('current_near_field_measurement', 'near_field_woofer'),
                     ('current_port_measurement', 'near_field_port')):
        identifier = (ui.get(ref) or {}).get('id')
        if identifier and key not in bundle:
            near = read_saved_measurement(measurement_db, identifier)
            response = speaker_input_from_measurement_payload(near['payload']) if near else None
            if response is None:
                raise ValueError('旧設定が参照する近接測定データがありません。元の測定DBを確認してください。')
            if bundle.get('kind') != SPEAKER_INPUT_BUNDLE_KIND:
                bundle = {**bundle, 'kind': SPEAKER_INPUT_BUNDLE_KIND, 'speaker_input': deepcopy(raw)}
            bundle[key] = speaker_response_payload(response)
            bundle[key + '_source_name'] = near['name']
    if io.get('speaker_impulse_raw') is not None:
        bundle['input_impulse'] = deepcopy(io['speaker_impulse_raw'])
        input_impulse(bundle)
    if io.get('speaker_input_definition') is not None:
        bundle['input_definition'] = deepcopy(io['speaker_input_definition'])
    if isinstance(ui.get('speaker_auto_iir_metadata'), dict):
        bundle['auto_iir_metadata'] = deepcopy(ui['speaker_auto_iir_metadata'])
    timing = io.get('speaker_timing_provenance')
    if timing is not None:
        bundle['timing_provenance'] = deepcopy(timing)
    item = dict(state='assigned', measurement_id=current.get('id') or 'legacy-' + assignment_id,
                name=io.get('speaker_source_name') or row['name'], response=deepcopy(raw),
                calibration_state=state, metadata=metadata, updated_at=date)
    bundle = preserve_handoff_context(bundle, item)
    provenance = timing_provenance_from_measurement_payload(bundle)
    if provenance is not None:
        item['timing_provenance'] = provenance
    if notes:
        item['recovery_notes'] = notes
    item['measurement_payload'] = bundle
    item['request_id'] = 'legacy-' + hashlib.sha256(json.dumps(
        [assignment_id, item], sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    return item


def embedded_original(payload):
    """Load a portable original through the existing hash/format validator."""
    import base64
    from phase_fir_designer.measurement.original import MeasurementOriginal
    value = payload.get('measurement_original')
    if value is None:
        return None
    try:
        return MeasurementOriginal.from_bytes(base64.b64decode(value['ir_npz'], validate=True),
            value['recipe'], value['calibration'], value['metadata'])
    except (KeyError, TypeError) as exc:
        raise ValueError('測定原本の保存形式が不正です。') from exc


def snapshot_original(path, identifier):
    import base64
    with sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True) as db:
        db.row_factory = sqlite3.Row
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='measurement_ir_originals'").fetchone():
            raise ValueError('旧測定の原本IRがありません。元の測定DBを確認してください。')
        row = db.execute('SELECT * FROM measurement_ir_originals WHERE measurement_id=?', (identifier,)).fetchone()
        if row is None:
            raise ValueError('旧測定の原本IRがありません。元の測定DBを確認してください。')
        value = dict(ir_npz=base64.b64encode(bytes(row['ir_npz'])).decode('ascii'),
            recipe=json.loads(row['recipe_json']), calibration=json.loads(row['calibration_json']),
            metadata=json.loads(row['metadata_json']))
    embedded_original({'measurement_original': value})
    return value
