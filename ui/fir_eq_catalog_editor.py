"""One editable list per catalog tab; application commits validated plans."""
from copy import deepcopy

import pandas as pd
import streamlit as st
from ui.eq_data_grid import data_editor

from ui.eq_table_editor import _current_rows, _digest
from utils import fir_eq_catalog
from utils.ui_localization import display_text


def _edited(widget, projection_key, token, current_token, defaults, tab, nyquist, commit, catalog=fir_eq_catalog):
    projection = st.session_state.get(projection_key)
    if (not projection or tuple(projection['token']) != token or current_token() != token
            or _digest(_current_rows(projection['rows'])) != projection['expected']):
        return
    plans = []
    try:
        pending = st.session_state.get(widget, {}).get('edited_rows', {})
        for index, edits in pending.items():
            if not 0 <= int(index) < len(projection['rows']):
                raise ValueError('EQ row is no longer available')
            row = projection['rows'][int(index)]
            changes = {key: value for key, value in edits.items() if key != '_pick'}
            if changes:
                kind, values, converting = catalog.validated_edit(row['prefix'], row['item'], changes,
                                                          tab, defaults, nyquist)
                plans.append((row, kind, values, converting))
        if not plans:
            return
        # The application checks all destination capacities before any mutation.
        commit(plans)
        if any(plan[3] for plan in plans):
            st.session_state.pop(projection_key, None)
        else:
            projection['expected'] = _digest(_current_rows(projection['rows']))
            projection['token'] = current_token()
            displayed = deepcopy(projection['rows'])
            for index, edits in pending.items():
                displayed[int(index)]['item'].update({k: v for k, v in edits.items() if k != '_pick'})
            if any(catalog.project_row(a['prefix'], a['item'], tab) != catalog.project_row(b['prefix'], b['item'], tab)
                   for a, b in zip(_current_rows(projection['rows']), displayed)):
                st.session_state.pop(projection_key, None)
        st.session_state.pop(projection_key + '_error', None)
    except ValueError as exc:
        st.session_state[projection_key + '_error'] = str(exc)
        st.session_state.pop(projection_key, None)


def render_catalog(rows, *, tab, key, nyquist, defaults, token, current_token,
                   commit, add, duplicate, delete, auto_available=True, catalog=fir_eq_catalog):
    projection_key = '_eq_projection_' + key
    error = st.session_state.pop(projection_key + '_error', None)
    if error:
        st.warning(display_text('EQ input was rejected. Check the field and allowed range:') + ' ' + display_text(str(error)))
    projection = st.session_state.get(projection_key)
    if not projection or projection['expected'] != _digest(rows) or tuple(projection['token']) != token:
        generation = int(st.session_state.get(projection_key + '_generation', 0)) + 1
        st.session_state[projection_key + '_generation'] = generation
        projection = {'rows': deepcopy(rows), 'expected': _digest(rows), 'token': token,
                      'widget': f'{key}_{generation}'}
        st.session_state[projection_key] = projection
    disabled = tab == 'Auto EQ' and not auto_available
    selected = []
    if rows:
        st.caption(display_text('Edit types and values directly. --- marks unused fields. Use Select to duplicate or delete.'))
        base = projection['rows']
        records = [{'_pick': False, '#': index + 1,
                    **catalog.project_row(row['prefix'], row['item'], tab)} for index, row in enumerate(base)]
        readonly = getattr(catalog, 'readonly_fields', ())
        for record in records:
            for field in readonly:
                if record.get(field) is not None:
                    record[field] = display_text(record[field])
        cells = [getattr(catalog, 'cell_config', lambda *_: {})(row['prefix'], row['item'], tab, nyquist) for row in base]
        optional = catalog.optional_fields(tab)
        columns = {'_pick': st.column_config.CheckboxColumn(display_text('Select'), width='small'),
                   '#': st.column_config.NumberColumn('#', width='small'),
                   '_kind': st.column_config.SelectboxColumn(display_text('Type'),
                       options=[kind.label for kind in catalog.TABS[tab]], width='medium', required=True)}
        for field in catalog.fields_for_tab(tab):
            if field.name in {'ripple_db', 'stop_db', 'lobe_height_db'} and not any(record.get(field.name) is not None for record in records):
                columns[field.name] = None
                continue
            label = display_text(field.label)
            if isinstance(field.default, bool):
                columns[field.name] = st.column_config.CheckboxColumn(label, width='small')
            elif field.options:
                columns[field.name] = st.column_config.SelectboxColumn(label,
                    options=[*field.options, '---'] if field.name in optional else list(field.options), width='small')
            else:
                columns[field.name] = st.column_config.NumberColumn(label, min_value=field.minimum,
                    max_value=nyquist if field.maximum is None else field.maximum,
                    step=field.step, format='%g', width='small')
        widget = projection['widget']
        data_editor(pd.DataFrame(records), key=widget, hide_index=True,
            height=min(330, 37 + 35 * len(records)), width='stretch', num_rows='fixed',
            column_config=columns, cell_config=cells, disabled=True if disabled else ['#', *readonly], placeholder='---',
            on_change=_edited, args=(widget, projection_key, token, current_token, defaults,
                                    tab, nyquist, commit, catalog))
        selected = [base[int(index)] for index, edits in st.session_state.get(widget, {}).get('edited_rows', {}).items()
                    if edits.get('_pick') and 0 <= int(index) < len(base)]
    else:
        st.caption(display_text('No filters in this group.'))
    with st.container(horizontal=True, gap='small'):
        if st.button(display_text('New filter'), key=key + '_add', disabled=disabled, type='primary'):
            add(catalog.TABS[tab][0].label)
            st.rerun()
        if st.button(display_text('Duplicate'), key=key + '_duplicate', disabled=disabled or not selected):
            duplicate(selected)
            st.rerun()
        if st.button(display_text('Delete'), key=key + '_delete', disabled=disabled or not selected):
            delete(selected)
            st.rerun()
