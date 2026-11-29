"""Keep list navigation local; propagate committed numerical changes to the app."""
from dataclasses import asdict
from functools import wraps
import json

import streamlit as st


def eq_editor_fragment(name):
    """Reuse the existing renderer/collector without skipping numerical edits.

    Tab switches run only the fragment. Changes made by its callbacks are
    detected after collection, outside the callback where app rerun is valid.
    The new signature is recorded before rerun so the next app pass settles.
    """
    def decorate(renderer):
        @st.fragment
        @wraps(renderer)
        def render(*args, **kwargs):
            values = renderer(*args, **kwargs)
            signature = json.dumps([asdict(item) for item in values], sort_keys=True)
            key = '_eq_fragment_signature_' + name
            previous = st.session_state.get(key)
            st.session_state[key] = signature
            if previous is not None and previous != signature:
                st.rerun(scope='app')
            return values
        return render
    return decorate
