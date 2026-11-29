"""Cooperative render boundaries using Streamlit's public session-state API."""


def yield_to_newer_request():
    """Let the runner stop an obsolete run before caching/delivering its result.

    Session State access is a runner yield point. Native numerical calls finish
    their current call; no private runner API or forced thread termination is used.
    """
    import streamlit as st

    st.session_state.get('_registry_context_generation', 0)
