"""Keep list navigation local; propagate committed numerical changes to the app."""
from dataclasses import asdict
from functools import wraps
import json

import streamlit as st


def local_editor_tabs(labels, *, key, default=None, on_change='ignore'):
    """Pre-render lightweight editors so navigation never queues behind a plot.

    Native browser tabs keep hidden editors mounted, including uncommitted cells
    and accepted cumulative edits. Do not put numerical design in these panels.
    Optional callbacks still notify owners of stage/quantity changes. Displaying
    a prepared panel does not wait for those notifications. This helper creates
    no domain state.
    """
    return st.tabs(labels, key=key, default=default if default in labels else labels[0],
                   on_change=on_change)


def eq_editor_fragment(name):
    """Reuse the existing renderer/collector without skipping numerical edits.

    Local tabs switch in the browser. Other editor events run the fragment.
    Changes made by its callbacks are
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
