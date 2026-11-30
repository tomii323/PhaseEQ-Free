"""Read matrix-owned settings without mounting a second editor."""


def retained_setting(state, key, default, *, min_value=None, max_value=None):
    # Detach values formerly owned by widgets from Streamlit's widget cleanup.
    value = state.get(key, default)
    if min_value is not None and max_value is not None:
        try:
            number = float(value)
        except (TypeError, ValueError):
            number = float(default)
        upper = max(min_value, max_value)
        value = type(default)(max(float(min_value), min(float(upper), number)))
    state[key] = value
    return value


def matrix_number_value(key, default, *, min_value=None, max_value=None):
    import streamlit as st

    return retained_setting(st.session_state, key, default, min_value=min_value, max_value=max_value)
