"""Hardware selection belongs to a method bundle, not the scientific request."""
from biopack.common import require


def bundle_requirements(capability, target):
    target = target or {}
    device = target.get('device', 'cpu')
    require(device in ('cpu', 'gpu', 'cuda'), 'E_HARDWARE', 'Unsupported target device')
    required = capability.get('environment', {}).get('requires_gpu', False)
    require(not required or device != 'cpu', 'E_HARDWARE',
            'Original method requires GPU; CPU target cannot satisfy it')
    return {'accelerator': 'nvidia' if device in ('gpu', 'cuda') else 'none',
            'gpu_selection': 'all' if device in ('gpu', 'cuda') else None,
            'selection_source': 'explicit_packaging_target',
            'method_requires_gpu': bool(required)}


def nvidia_required(requirements):
    if requirements is None:
        return False  # Historical CPU bundles have no hardware declaration.
    require(isinstance(requirements, dict), 'E_HARDWARE', 'Invalid runtime requirements')
    require(requirements.get('accelerator') in ('none', 'nvidia'), 'E_HARDWARE',
            'Unsupported accelerator; no implicit CPU fallback')
    enabled = requirements['accelerator'] == 'nvidia'
    require(requirements.get('gpu_selection') == ('all' if enabled else None),
            'E_HARDWARE', 'Unsupported GPU selection')
    return enabled
