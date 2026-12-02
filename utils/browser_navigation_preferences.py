"""Shared navigation-notice preference, independent of DSP/project settings."""
import json

from utils.ui_language import language_path, save_ui_preference

PREFERENCE_KEY = 'browser_navigation_notice_enabled'


def read_navigation_notice_enabled(path=None):
    path = path or language_path()
    payload = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    if not isinstance(payload, dict):
        raise ValueError('UI preferences must be a JSON object')
    value = payload.get(PREFERENCE_KEY, True)
    if not isinstance(value, bool):
        raise ValueError('Navigation notice preference must be a boolean')
    return value


def save_navigation_notice_enabled(value, path=None):
    if not isinstance(value, bool):
        raise ValueError('Navigation notice preference must be a boolean')
    save_ui_preference(PREFERENCE_KEY, value, path)
