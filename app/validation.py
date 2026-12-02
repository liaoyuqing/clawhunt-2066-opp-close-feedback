"""Primitive validation helpers shared by the request schemas.

The checks live in free functions on purpose: the reverse control suite can
switch one rule off and observe that the boundary case is then accepted,
which proves that the rule is load bearing instead of decorative.
"""
from __future__ import annotations


def ensure_integer_cents(value: object, field_name: str) -> int:
    """Return the value as integer cents or raise ValueError.

    Money is stored in integer cents.  Fractional numbers, decimal strings and
    booleans are rejected; negative amounts are rejected as well.  Zero is a
    legal amount and is accepted.
    """
    if isinstance(value, bool):
        raise ValueError(field_name + " must be an integer number of cents, booleans are rejected")
    if isinstance(value, float):
        raise ValueError(field_name + " must be an integer number of cents, fractional values are rejected")
    if isinstance(value, str):
        raise ValueError(field_name + " must be an integer number of cents, strings are rejected")
    if not isinstance(value, int):
        raise ValueError(field_name + " must be an integer number of cents")
    if value < 0:
        raise ValueError(field_name + " must not be negative")
    return value


def ensure_integer_rating(value: object, field_name: str) -> int:
    """Return the value as a satisfaction score between 1 and 5.

    The score is an integer on the 1 to 5 scale.  Zero, six, fractional and
    string values are rejected; the field itself stays optional.
    """
    if isinstance(value, bool):
        raise ValueError(field_name + " must be an integer between 1 and 5, booleans are rejected")
    if isinstance(value, float):
        raise ValueError(field_name + " must be an integer between 1 and 5, fractional values are rejected")
    if isinstance(value, str):
        raise ValueError(field_name + " must be an integer between 1 and 5, strings are rejected")
    if not isinstance(value, int):
        raise ValueError(field_name + " must be an integer between 1 and 5")
    if not 1 <= value <= 5:
        raise ValueError(field_name + " must be between 1 and 5")
    return value
