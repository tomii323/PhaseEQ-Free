"""Channel editor navigation, independent of Assignment generation and DSP."""
import json
import uuid
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from utils.composite_exchange import list_active_phaseeq_sessions, read_composite_assignment
from utils.exchange_io import atomic_bytes


EDITOR_PAGES = frozenset({'IIR EQ', 'FIR EQ', 'Multiway Assignment'})


def editor_url(base_url, assignment_id, channel_id, page):
    if page not in EDITOR_PAGES:
        raise ValueError('Unsupported editor page')
    parts = urlsplit(base_url)
    query = dict(parse_qsl(parts.query))
    query.pop('target_edit', None)
    query.update(page=page, assignment=assignment_id, channel=channel_id, editor_nav=uuid.uuid4().hex)
    return urlunsplit(parts._replace(query=urlencode(query)))


def editor_session(root, channel_id):
    sessions = [item for item in list_active_phaseeq_sessions(root)
                if item.mode in {'Standalone', 'Assignment'}]
    return max(sessions, key=lambda item: (item.channel_id == channel_id, item.updated_at), default=None)


def request_editor(root, assignment_id, channel_id, page):
    if page not in EDITOR_PAGES:
        raise ValueError('Unsupported editor page')
    assignment = read_composite_assignment(root, assignment_id, require_current=True)
    if assignment is None or assignment.channel_id != channel_id:
        raise ValueError('Channel Assignment is unavailable')
    session = editor_session(root, channel_id)
    if session is None:
        return None
    payload = dict(id=uuid.uuid4().hex, session_id=session.session_id,
                   assignment_id=assignment_id, channel_id=channel_id, page=page)
    atomic_bytes(Path(root) / 'editor_navigation' / f'{session.session_id}.json',
                 json.dumps(payload).encode())
    return payload


def read_editor_request(root, session_id):
    if not session_id or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_' for c in session_id):
        return None
    try:
        payload = json.loads((Path(root) / 'editor_navigation' / f'{session_id}.json').read_text())
    except (OSError, ValueError):
        return None
    if (isinstance(payload, dict) and payload.get('session_id') == session_id
            and payload.get('page') in EDITOR_PAGES
            and all(isinstance(payload.get(key), str) and payload[key]
                    for key in ('id', 'assignment_id', 'channel_id'))):
        return payload
    return None
