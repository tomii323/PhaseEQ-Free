"""Native numeric input with separate display precision and editing value."""
from hashlib import sha256
import re

from utils.display_rounding import format_for_display


def display_digits(number_format, value):
    if number_format is None:
        return 0 if isinstance(value, int) and not isinstance(value, bool) else 2
    match = re.fullmatch(r'%[+ 0-]*(?:\d+)?(?:\.(\d+))?([fdiu])', number_format)
    if match is None:
        return None
    return int(match[1] or 6) if match[2] == 'f' else 0


def number_input(label, *args, container=None, **kwargs):
    """Retain native state, validation, callbacks, bounds and keyboard behavior."""
    import streamlit as st
    host = st if container is None else container
    key = kwargs.get('key')
    value = st.session_state.get(key) if key is not None else None
    if value is None:
        value = kwargs.get('value', args[2] if len(args) > 2 else
                           kwargs.get('min_value', args[0] if args else 0))
    number_format = kwargs.get('format')
    digits = display_digits(number_format, value)
    if digits is None:
        return host.number_input(label, *args, **kwargs)
    identity = sha256(str(key if key is not None else label).encode()).hexdigest()[:20]
    scope = f'precision_{identity}'
    render = dict(kwargs, format='%s')
    with host.container(key=scope, gap=None):
        result = st.number_input(label, *args, **render)
        text = '' if result is None else format_for_display(result, digits)
        st.html(f'''<style>
        .st-key-{scope} [data-testid="stNumberInputContainer"] {{position:relative}}
        .st-key-{scope} [data-testid="stNumberInputContainer"]:not(:focus-within) input {{color:transparent}}
        .st-key-{scope} [data-testid="stNumberInputContainer"]:not(:focus-within)::after {{
            content:"{text}";position:absolute;left:12px;top:50%;transform:translateY(-50%);
            pointer-events:none;color:var(--st-text-color);font:inherit;
        }}
        </style>''')
    return result
