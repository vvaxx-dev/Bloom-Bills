"""Helpers for tolerating non-standard numeric values in old JSON saves."""

import math


def clean_nonfinite(value):
    """Replace NaN and infinities with None, preserving all other JSON data."""
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, list):
        return [clean_nonfinite(item) for item in value]
    if isinstance(value, dict):
        return {key: clean_nonfinite(item) for key, item in value.items()}
    return value
