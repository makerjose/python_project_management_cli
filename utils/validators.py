"""Input checks shared by models and the CLI."""

from __future__ import annotations

import re

_EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def validate_name(name: str) -> str:
    """Strip surrounding space and reject an empty name.

    Args:
        name: Raw name from a command or a JSON record.

    Returns:
        A single-spaced name.

    Raises:
        ValueError: The value is not a string, is blank, or is too long.
    """
    if not isinstance(name, str):
        raise ValueError("Name must be a string")
    cleaned = " ".join(name.split())
    if not cleaned:
        raise ValueError("Name cannot be empty")
    if len(cleaned) > 80:
        raise ValueError("Name cannot exceed 80 characters")
    return cleaned


def validate_email(email: str | None) -> str | None:
    """Validate an optional email address.

    Args:
        email: Raw email, an empty string, or None when omitted.

    Returns:
        The trimmed address, or None when no email was provided.

    Raises:
        ValueError: The value is present but not a usable email address.
    """
    if email is None:
        return None
    if not isinstance(email, str):
        raise ValueError("Email must be a string")
    cleaned = email.strip()
    if cleaned == "":
        return None
    if not _EMAIL_PATTERN.fullmatch(cleaned):
        raise ValueError(f"Invalid email address: {email}")
    return cleaned


def validate_title(title: str) -> str:
    """Strip surrounding space and reject an empty title.

    Args:
        title: Raw project or task title.

    Returns:
        A single-spaced title.

    Raises:
        ValueError: The value is not a string, is blank, or is too long.
    """
    if not isinstance(title, str):
        raise ValueError("Title must be a string")
    cleaned = " ".join(title.split())
    if not cleaned:
        raise ValueError("Title cannot be empty")
    if len(cleaned) > 120:
        raise ValueError("Title cannot exceed 120 characters")
    return cleaned


def validate_description(description: str | None) -> str:
    """Normalize an optional description.

    Args:
        description: Raw description, or None.

    Returns:
        The trimmed description. None becomes an empty string.

    Raises:
        ValueError: The value is not text or exceeds the length limit.
    """
    if description is None:
        return ""
    if not isinstance(description, str):
        raise ValueError("Description must be a string")
    cleaned = description.strip()
    if len(cleaned) > 2000:
        raise ValueError("Description cannot exceed 2000 characters")
    return cleaned


def require_positive_int(value: object, label: str) -> int:
    """Convert an id-like value to a positive integer.

    Booleans and floats are rejected so values such as True or 1.5 are not
    silently stored as ids.

    Args:
        value: Candidate id from a call site or a JSON field.
        label: Field name used in the error message.

    Returns:
        The validated integer.

    Raises:
        ValueError: The value is missing, fractional, or less than 1.
    """
    if isinstance(value, bool) or isinstance(value, float):
        raise ValueError(f"{label} must be an integer")
    if isinstance(value, int):
        number = value
    elif isinstance(value, str) and value.strip().isdigit():
        number = int(value.strip())
    else:
        raise ValueError(f"{label} must be an integer")
    if number < 1:
        raise ValueError(f"{label} must be a positive integer")
    return number


def split_names(raw: str | None) -> list[str]:
    """Split a comma-separated list of names into trimmed parts.

    Args:
        raw: Text such as 'Alex, Sam', or None.

    Returns:
        Names with empty pieces removed.
    """
    if raw is None:
        return []
    if not isinstance(raw, str):
        raise ValueError("Names must be provided as text")
    return [part.strip() for part in raw.split(",") if part.strip()]
