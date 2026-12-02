"""Presentation of current routes and historical sources; never changes settings."""
from utils.ui_localization import display_text


def revision_label(record):
    if record.source.get('operation') == 'before-legacy-adoption':
        return f'{record.revision} · ' + display_text('旧設定読込前の退避')
    return str(record.revision)


def system_label(system):
    return f'{system.mode} · {system.name} · rev {system.revision}'


def source_label(source, identities=None):
    if not source:
        return display_text('新規設定（旧登録の採用なし）')
    identity = (identities or {}).get((source.get('system_id'), source.get('revision')), {})
    mode = source.get('mode') or identity.get('mode') or display_text('構成不明')
    name = source.get('system_name') or identity.get('name') or display_text('旧System')
    unit = ' '.join(str(source.get(key) or '') for key in ('group', 'band')).strip()
    return f'{mode} / {unit or source.get("name", "---")} · {name} · rev {source.get("revision", "---")}'


def current_route_label(number, mode, routes):
    assigned = [key.replace(':', ' ') for key, value in routes.items() if value == number]
    return f'{mode} / {", ".join(assigned)}' if assigned else display_text('未割当（設定は保持）')


def effective_source_number(number, routes, common):
    if common:
        for key, value in routes.items():
            if value == number and key.startswith('Right:'):
                return routes.get('Left:' + key.split(':', 1)[1]) or number
    return number
