"""Choose the displayed quantity without changing EQ or DSP configuration."""
import streamlit as st

from utils.ui_localization import display_text, localized_formatter


def eq_graph_quantities(navigation_page):
    if navigation_page not in {'IIR EQ', 'FIR EQ'}:
        return True, True
    prefix = 'iir' if navigation_page == 'IIR EQ' else 'fir'
    view = str(st.session_state.get('fir_eq_catalog_tab' if prefix == 'fir' else '_iir_list_tab_Gain', 'PEQ / Shelf'))
    default = 'Phase' if view == 'HP / LP / AP' and prefix == 'fir' else 'Gain'
    legacy_key = f'_eq_graph_quantity_{prefix}_{view}'
    if prefix == 'iir':
        default = st.session_state.get(legacy_key, default)
    key = '_eq_graph_quantity_iir' if prefix == 'iir' else legacy_key
    remembered = dict(st.session_state.get('_eq_graph_quantity_values', {}))
    default = remembered.get(key, default)
    selected = st.segmented_control(display_text('Displayed response'),
        ['Gain', 'Phase', 'Gain + Phase'], default=default, required=True,
        key=key, format_func=localized_formatter(str))
    remembered[key] = selected
    st.session_state['_eq_graph_quantity_values'] = remembered
    return selected != 'Phase', selected != 'Gain'
