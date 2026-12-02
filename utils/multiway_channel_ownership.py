"""Resolve editable owners independently of topology and widget projection."""
from copy import deepcopy


def seed_shared_sub(output, *, common, replace=False):
    """Capture the active source once; keep the two legacy banks untouched."""
    if output.get('shared_sub') is not None and not replace:
        return
    kind = 'common' if common and output.get('common') is not None else 'independent'
    source = output.get('common_processing', output) if kind == 'common' else output
    if replace and output.get('shared_sub') is not None:
        output.setdefault('shared_sub_history', []).append({
            key: deepcopy(output.get(key)) for key in
            ('shared_sub', 'shared_sub_processing', 'shared_sub_origin')})
    output['shared_sub'] = deepcopy(output[kind])
    output['shared_sub_processing'] = {key: deepcopy(source.get(key)) for key in ('assets', 'phaseeq')}
    output['shared_sub_origin'] = kind


def restore_shared_sub(output, source):
    """Explicit source selection preserves the edited bank for later recovery."""
    if source in ('independent', 'common'):
        if output.get(source) is None:
            raise ValueError('Shared SUB source is absent')
        seed_shared_sub(output, common=source == 'common', replace=True)
        return
    history = output.get('shared_sub_history', [])
    if not isinstance(source, str) or not source.isdecimal() or not 0 <= int(source) < len(history):
        raise ValueError('Shared SUB history is absent')
    snapshot = deepcopy(history[int(source)])
    output.setdefault('shared_sub_history', []).append({
        key: deepcopy(output[key]) for key in snapshot})
    output.update(snapshot)


def adopt_imported_shared_sub(output, previous):
    """Replace an explicitly selected shared owner after all sources validate."""
    if previous.get('shared_sub_history'):
        output['shared_sub_history'] = deepcopy(previous['shared_sub_history'])
    if previous.get('shared_sub') is not None:
        output.setdefault('shared_sub_history', []).append({
            key: deepcopy(previous.get(key)) for key in
            ('shared_sub', 'shared_sub_processing', 'shared_sub_origin', 'measurements', 'source')})
    for key in ('shared_sub', 'shared_sub_processing', 'shared_sub_origin'):
        output.pop(key, None)
    seed_shared_sub(output, common=False)


def channel_owner(number, *, group, band, routes, common):
    if group == 'Sub' and band == 'SUB':
        return dict(number=number, owner=number, kind='shared_sub', band=band, group=group)
    left = routes.get(f'Left:{band}', number) if group == 'Right' and common else number
    return dict(number=number, owner=left, kind='common' if common else 'independent', band=band, group=group)


def right_shared_cells(specs, bindings, owners):
    """Mark only editable Right aliases of the matching Left cell."""
    left_columns = {band: f'channel_{i}' for i, (band, prefix, _label) in enumerate(specs)
                    if owners.get(prefix, {}).get('group') == 'Left'}
    result = {}
    for (row, column), target in bindings.items():
        band, prefix, _label = specs[int(column.split('_')[-1])]
        group = owners.get(prefix, {}).get('group')
        left = bindings.get((row, left_columns.get(band)))
        if group == 'Right' and left and left.key == target.key and not target.disabled:
            result[row, column] = left_columns[band]
    return result
