"""Direct EQ table editing; domain ownership and DSP stay with the caller."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
import hashlib
import json

import pandas as pd
import streamlit as st
from ui.eq_data_grid import data_editor

from utils.eq_table_model import IIR_TYPE_LABELS, row_values, schema, validate_patch
from utils.ui_localization import display_text


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def _current_rows(rows):
    result = deepcopy(rows)
    for row in result:
        row['item'] = next((dict(item) for item in st.session_state.get(row['list_key'], [])
                            if item['id'] == row['item']['id']), row['item'])
    return result


def _edited(key, projection_key, token, fields, nyquist, apply_patch, current_token):
    projection = st.session_state.get(projection_key)
    if not projection or tuple(projection['token']) != token or current_token() != token:
        return
    if _digest(_current_rows(projection['rows'])) != projection['expected']:
        st.session_state.pop(projection_key, None)
        return
    pending = st.session_state.get(key, {}).get('edited_rows', {})
    live_rows = _current_rows(projection['rows'])
    patches = []
    try:
        for index, edits in pending.items():
            if not 0 <= int(index) < len(projection['rows']):
                raise ValueError('EQ row is no longer available')
            # Cumulative edits can return to the original value. Compare with
            # the accepted registry, rather than dropping that return as a no-op.
            row = live_rows[int(index)]
            changes = {k: v for k, v in edits.items() if k != '_pick'}
            if 'kind' in changes:
                changes['kind'] = next((kind for kind, label in IIR_TYPE_LABELS.items()
                                        if display_text(label) == changes['kind']), changes['kind'])
            patch = validate_patch(row['item'], changes, fields, nyquist,
                                   iir=row['prefix'].removeprefix('target_') == 'iir_filter')
            if patch:
                patches.append((row, patch))
        # No partial application if any row is invalid.
        for row, patch in patches:
            apply_patch(row['list_key'], row['item']['id'], patch)
        accepted = _current_rows(projection['rows'])
        projection['expected'] = _digest(accepted)
        projection['token'] = current_token()
        displayed = deepcopy(projection['rows'])
        for index, edits in pending.items():
            displayed[int(index)]['item'].update({k: v for k, v in edits.items() if k != '_pick'})
        if any(row_values(a['item'], fields) != row_values(b['item'], fields)
               for a, b in zip(accepted, displayed)):
            # Quantized Q and coupled overlap changes must be visible too.
            st.session_state.pop(projection_key, None)
        else:
            st.session_state[projection_key] = projection
        st.session_state.pop(projection_key + '_error', None)
    except ValueError as exc:
        st.session_state[projection_key + '_error'] = str(exc)
        st.session_state.pop(projection_key, None)


def render_eq_table(rows, group, *, key, nyquist, token, current_token, apply_patch,
                    duplicate, delete, disabled=False):
    """Use stable row IDs and invalidate projections across restore/context changes."""
    fields = schema(group)
    if rows and all(row['prefix'].startswith('target_') for row in rows):
        fields = tuple(replace(field, options=tuple(value for value in field.options if value != 'ntm4'))
                       if field.name in {'family', 'allpass_preset'} else field for field in fields)
    projection_key = '_eq_projection_' + key
    digest = _digest(rows)
    projection = st.session_state.get(projection_key)
    if not projection or projection['expected'] != digest or tuple(projection['token']) != token:
        generation = int(st.session_state.get(projection_key + '_generation', 0)) + 1
        st.session_state[projection_key + '_generation'] = generation
        projection = {'rows': deepcopy(rows), 'expected': digest, 'token': token,
                      'widget': f'{key}_{generation}'}
        st.session_state[projection_key] = projection
    error = st.session_state.pop(projection_key + '_error', None)
    if error:
        st.warning(display_text('EQ input was rejected. Check the field and allowed range:') + ' ' + display_text(error))
    if not rows:
        st.caption(display_text('No filters in this group.'))
        return
    base = projection['rows']
    records = [{'_pick': False, '#': row['number'], 'Type': row['label'], **row_values(row['item'], fields)} for row in base]
    for record, row in zip(records, base):
        if 'kind' in record:
            record['kind'] = display_text(IIR_TYPE_LABELS.get(record['kind'], record['kind']))
            record['Origin'] = display_text('Auto' if row['item'].get('origin') == 'auto' else 'Manual')
    if group == 'iir_coefficients':
        for record, row in zip(records, base):
            record.update(dict(zip(('b0', 'b1', 'b2', 'a0', 'a1', 'a2'), row['item'].get('coefficients', ()))))
            record['Sample rate Hz'] = row['item'].get('coefficient_sample_rate', 0)
    columns = {'_pick': st.column_config.CheckboxColumn(display_text('Select'), width='small'),
               '#': st.column_config.NumberColumn('#', width='small'),
               'Type': st.column_config.TextColumn(display_text('Type'), width='small'),
               'Origin': st.column_config.TextColumn(display_text('Origin'), width='small')}
    if any(field.name == 'kind' for field in fields):
        columns['Type'] = None
    for field in fields:
        label = display_text(field.label)
        if isinstance(field.default, bool):
            columns[field.name] = st.column_config.CheckboxColumn(label, width='small', required=True)
        elif field.options:
            options = ([display_text(IIR_TYPE_LABELS[value]) for value in field.options]
                       if field.name == 'kind' else list(field.options))
            columns[field.name] = st.column_config.SelectboxColumn(label, options=options, required=True,
                                                                  width='small', help=label)
        else:
            columns[field.name] = st.column_config.NumberColumn(label, min_value=field.minimum,
                max_value=nyquist if field.maximum is None else field.maximum,
                step=field.step, format='%.2f' if field.name == 'phase_deg' else '%g', required=True,
                width='small', help=label)
    readonly = [name for name in records[0] if name not in {f.name for f in fields} | {'_pick'}]
    frame = pd.DataFrame(records)
    widget = projection['widget']
    cells = None
    if group.startswith('iir_'):
        from phase_fir_designer.config import iir_q_bounds
        cells = [{'q': dict(zip(('min','max'),iir_q_bounds(
            row['item'].get('kind','peq'),row['item'].get('family','butterworth'))))} for row in base]
    data_editor(frame, key=widget, hide_index=True, height=min(330, 37 + 35 * len(frame)),
                   width='stretch', num_rows='fixed', column_config=columns, cell_config=cells,
                   disabled=True if disabled else readonly, on_change=_edited,
                   args=(widget, projection_key, token, fields, nyquist, apply_patch, current_token))
    selected = [base[int(index)] for index, edits in st.session_state.get(widget, {}).get('edited_rows', {}).items()
                if edits.get('_pick') and 0 <= int(index) < len(base)]
    with st.container(horizontal=True, gap='small'):
        if st.button(display_text('Duplicate'), key=key + '_duplicate', disabled=disabled or not selected):
            duplicate(selected)
            st.rerun()
        if st.button(display_text('Delete'), key=key + '_delete', disabled=disabled or not selected):
            delete(selected)
            st.rerun()
