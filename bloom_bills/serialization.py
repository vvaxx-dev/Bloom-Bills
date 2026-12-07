"""Helpers for tolerating non-standard numeric values in old JSON saves."""

import math


def safe_int(value, default=0):
    """Coerce a saved scalar to int, rejecting booleans and falling back for junk."""
    if isinstance(value, bool):
        return default
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return default


def safe_float(value, default=0.0):
    """Coerce a saved scalar to a finite float, rejecting booleans and junk."""
    if isinstance(value, bool):
        return default
    try:
        result = float(value)
        return result if math.isfinite(result) else default
    except (TypeError, ValueError, OverflowError):
        return default


def clean_nonfinite(value):
    """Replace NaN and infinities with None, preserving all other JSON data."""
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, list):
        return [clean_nonfinite(item) for item in value]
    if isinstance(value, dict):
        return {key: clean_nonfinite(item) for key, item in value.items()}
    return value
