"""Base person type shared by people stored in the tracker."""

from __future__ import annotations

from utils.validators import validate_email, validate_name


class Person:
    """A named person with an optional email address.

    User extends this class. Validation lives here so every subclass
    rejects blank names and malformed emails the same way.
    """

    def __init__(self, name: str, email: str | None = None) -> None:
        """Store a validated name and email.

        Args:
            name: Display name. Blank values are rejected.
            email: Optional email address. None means no email was provided.
        """
        self.name = name
        self.email = email

    @property
    def name(self) -> str:
        """Return the person's display name."""
        return self._name

    @name.setter
    def name(self, value: str) -> None: #
        """Set the display name after trimming and validating it."""
        self._name = validate_name(value)

    @property
    def email(self) -> str | None:
        """Return the email address, or None when one was not provided."""
        return self._email

    @email.setter
    def email(self, value: str | None) -> None:
        """Set the email address, allowing None or a valid address."""
        self._email = validate_email(value)

    def __str__(self) -> str:
        """Return a readable one-line description."""
        if self.email:
            return f"{self.name} <{self.email}>"
        return self.name

    def __repr__(self) -> str:
        """Return a developer-facing representation."""
        return f"Person(name={self.name!r}, email={self.email!r})"
