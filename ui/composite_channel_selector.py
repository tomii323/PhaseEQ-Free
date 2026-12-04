"""Compact channel presentation; switching remains owned by composite_context."""
from dataclasses import dataclass

import streamlit as st

from utils.ui_localization import display_text


_BANDS = ('Fullrange', 'High', 'High-Mid', 'Mid', 'Low-Mid', 'Low', 'SUB')
_GROUPS = ('Left', 'Right', 'Sub', 'Main')
SWITCHER_KEY = 'composite_phaseeq_channel_switcher'
MENU_GENERATION_KEY = '_channel_toolbar_menu_generation'


def close_channel_toolbar_menu():
    # A new native popover identity closes the menu before a modal opens.
    # No widget open/close rerun or editor/configuration state is required.
    st.session_state[MENU_GENERATION_KEY] = int(st.session_state.get(MENU_GENERATION_KEY, 0)) + 1


def channel_toolbar_menu_key():
    return f'workspace_multiway_actions_{st.session_state.get(MENU_GENERATION_KEY, 0)}'


def assignment_items(assignments, *, workspace=None):
    """Match matrix columns: each band's Left/Right pair, then common SUB."""
    rank = lambda values, value: values.index(value) if value in values else len(values)
    channels = {row['channel_id']: row for row in (workspace or {}).get('channels', ())}

    def current_group(item):
        # A retained Assignment can predate a common/independent SUB switch.
        # Use the current roster for presentation, never rewrite its owner.
        row = channels.get(getattr(item, 'channel_id', ''), {})
        return row.get('group', item.group) if row.get('way') == item.way else item.group

    result = []
    for item in sorted(assignments, key=lambda item: (
            rank(_BANDS, item.way), rank(_GROUPS, current_group(item)), item.assignment_id)):
        group = current_group(item)
        label = (item.way if item.channel_name in (item.way, f'{item.group} {item.way}', f'{group} {item.way}')
                 else item.channel_name)
        if group in ('Left', 'Right'):
            label = ('L-' if group == 'Left' else 'R-') + label
        elif group == 'Sub' and item.way == 'SUB':
            label = 'SUB'
        result.append((item, label))
    return tuple(result)


def _queue_selection(state, widget_key, queue):
    identifier = state.get(widget_key)
    if identifier is not None and identifier != state.get(SWITCHER_KEY, ''):
        state[SWITCHER_KEY] = identifier
        queue(state)


def render_toolbar_styles():
    """Keep one toolbar row; overflow scrolls without changing DSP state."""
    st.html('''<style>
    .st-key-compact_workspace { min-width: 0; }
    .st-key-workspace_row { flex-wrap: nowrap !important; }
    .st-key-compact_workspace [data-testid="stLayoutWrapper"] { flex-shrink: 0; }
    .st-key-workspace_channels { min-width: 0; overflow-x: auto; }
    .st-key-workspace_row > [data-testid="stLayoutWrapper"]:has(.st-key-workspace_channels) {
        min-width: 0; flex: 1 1 0 !important;
    }
    .st-key-compact_workspace [data-testid="stHorizontalBlock"],
    .st-key-compact_workspace [role="radiogroup"] { flex-wrap: nowrap; }
    .st-key-compact_workspace [data-testid="stButtonGroup"] { min-width: max-content; }
    .st-key-compact_workspace button p { white-space: nowrap; }
    .st-key-compact_context { overflow: visible; flex-wrap: nowrap !important; min-width: max-content; }
    .st-key-compact_context .rf-context-summary { flex-wrap: nowrap; min-width: max-content; }
    .st-key-compact_context .rf-context-summary strong { max-width: none; overflow-wrap: normal; white-space: nowrap; flex-shrink: 0; }
    .st-key-compact_context .rf-context-summary span { white-space: nowrap; }
    .st-key-compact_context [data-testid="stLayoutWrapper"] { min-width: max-content; flex-shrink: 0; }
    .st-key-compact_context [data-testid="stColumn"] { min-width: max-content; }
    </style>''')


@dataclass(frozen=True)
class ChannelToolbar:
    selection: object
    status: object
    actions: object
    details: object
    shutdown: object


def reserve_channel_toolbar():
    render_toolbar_styles()
    with st.container(key='compact_workspace', gap='xsmall'):
        with st.container(key='workspace_row', horizontal=True, gap='xsmall', vertical_alignment='center'):
            selection = st.container(key='workspace_channels', horizontal=True, width='stretch', gap='xsmall', vertical_alignment='center')
            status = st.container(horizontal=True, width='content', gap='xsmall', vertical_alignment='center')
            actions = st.container(key='workspace_actions', horizontal=True, width='content', gap='xsmall', vertical_alignment='center')
            details = st.container(horizontal=True, width='content', gap='xsmall', vertical_alignment='center')
            shutdown = st.container(horizontal=True, width='content', gap='xsmall', vertical_alignment='center')
    return ChannelToolbar(selection, status, actions, details, shutdown)


def render_channel_selector(assignments, active_id, queue, *, updated=False, help_text=None, workspace=None):
    labels = {'': display_text('単独'), **{
        item.assignment_id: label for item, label in assignment_items(assignments, workspace=workspace)}}
    widget_key = '_composite_channel_selection'
    st.session_state[widget_key] = active_id if active_id in labels else ''
    st.segmented_control(display_text('編集対象'), list(labels), required=True, width='content',
        format_func=lambda identifier: labels[identifier] + (
            ' ↻' if updated and identifier == active_id else ''), key=widget_key,
        on_change=_queue_selection, args=(st.session_state, widget_key, queue),
        label_visibility='collapsed', help=help_text)
    return st.session_state.get(SWITCHER_KEY, active_id)
