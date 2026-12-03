"""Optional output-owned fitted AP stages; old pools default to no stages."""
from copy import deepcopy
import math


def validate_sections(sections, sample_rate=None):
    from crossover_engine.alignment import validate_alignment
    if not isinstance(sections, list):
        raise ValueError('Output AP sections must be a list')
    for item in sections:
        if not isinstance(item, dict) or not isinstance(item.get('frequency_hz'), (int, float)) or isinstance(item['frequency_hz'], bool) or not math.isfinite(item['frequency_hz']) or item['frequency_hz'] <= 0:
            raise ValueError('Invalid output AP frequency')
    # A pool is shared across Fs; Nyquist is checked at projection into a System.
    rate = sample_rate or max([48000., *(item['frequency_hz'] * 4 for item in sections)])
    validate_alignment(dict(acoustic_target=False, polarity=1, allpass=sections), rate)


def capture_alignment(state, prefix):
    from utils.multiway_output_state import collect_changes
    defaults = dict(auto_alignment_delay=0., auto_alignment_measurement_delay_samples=None,
                    auto_alignment_allpass=[])
    collect_changes(state, {f'{prefix}_{field}': deepcopy(state.get(f'{prefix}_{field}', default))
                           for field, default in defaults.items()})


def legacy_sections(sections, sample_rate):
    """Apply the existing legacy defaults before validating the adopted bank."""
    result = []
    for item in sections:
        if not isinstance(item, dict):
            raise ValueError('Invalid legacy AP section')
        result.append(dict(item, q=item.get('q', 0.), order=item.get('order', 2),
                           polarity=item.get('polarity', 1)))
    validate_sections(result, sample_rate)
    return deepcopy(result)
