"""Conservative equality for valid R package numeric-version strings only."""
import re


def r_version_parts(value):
    if not isinstance(value, str) or not re.fullmatch(r'[0-9]+(?:[.-][0-9]+)+', value):
        return None
    parts = [int(x) for x in re.split(r'[.-]', value)]
    while len(parts) > 2 and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def r_versions_equal(left, right):
    a, b = r_version_parts(left), r_version_parts(right)
    return a is not None and b is not None and a == b
