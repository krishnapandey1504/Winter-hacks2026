"""Strict server-side input validation helpers for BlanketRun."""

from __future__ import annotations

import re
from typing import Any

PHONE_OR_EMAIL_RE = re.compile(r"(^[^@\s]+@[^@\s]+\.[^@\s]+$)|(^[+\d][\d\s\-()]{6,20}$)")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^[+\d][\d\s\-()]{6,20}$")

VALID_URGENCIES = {"critical", "high", "medium", "low"}
VALID_SHELTER_STATUSES = {"active", "at_capacity", "paused"}
VALID_TASK_TRANSITIONS = {
    "claimed": {"picked_up", "cancelled"},
    "picked_up": {"delivered_to_depot"},
}
VALID_DISTRIBUTION_TRANSITIONS = {
    "allocated": {"dispatched", "cancelled"},
    "dispatched": {"delivered", "cancelled"},
}


def clean_str(data: dict[str, Any], field: str, *, required: bool = True, max_len: int = 200) -> tuple[str | None, str | None]:
    raw = data.get(field)
    if raw is None:
        if required:
            return None, f"'{field}' is required."
        return "", None
    val = str(raw).strip()
    if required and not val:
        return None, f"'{field}' is required."
    if len(val) > max_len:
        return None, f"'{field}' must be at most {max_len} characters."
    return val, None


def clean_int(
    data: dict[str, Any],
    field: str,
    *,
    min_value: int = 1,
    max_value: int = 100000,
    required: bool = True,
) -> tuple[int | None, str | None]:
    raw = data.get(field)
    if raw is None or raw == "":
        if required:
            return None, f"'{field}' is required."
        return None, None
    if isinstance(raw, bool):
        return None, f"'{field}' must be a whole number."
    try:
        num = int(raw)
        if str(raw).strip() not in {str(num), f"+{num}"} and isinstance(raw, str):
            return None, f"'{field}' must be a whole number."
        if isinstance(raw, float) and not raw.is_integer():
            return None, f"'{field}' must be a whole number."
    except (ValueError, TypeError):
        return None, f"'{field}' must be a whole number."
    if num < min_value or num > max_value:
        return None, f"'{field}' must be between {min_value} and {max_value}."
    return num, None


def validate_contact(value: str) -> str | None:
    if not PHONE_OR_EMAIL_RE.match(value):
        return "Contact must be a valid phone number or email address."
    return None


def validate_phone(value: str) -> str | None:
    if not PHONE_RE.match(value):
        return "Phone number must contain 7-20 digits and optional +, -, spaces, or parentheses."
    return None


def validate_email_optional(value: str) -> str | None:
    if value and not EMAIL_RE.match(value):
        return "Email address format is invalid."
    return None


def parse_positive_id(raw: str | None) -> int | None:
    if raw is None:
        return None
    try:
        val = int(raw)
        return val if val > 0 else None
    except ValueError:
        return None
