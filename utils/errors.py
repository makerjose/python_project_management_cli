"""Expected failures raised by storage and tracker operations."""


class ProjectTrackerError(Exception):
    """Base class for errors the CLI can show without a traceback."""

class NotFoundError(ProjectTrackerError):
    """Raised when a requested user, project, or task does not exist."""

class DuplicateError(ProjectTrackerError):
    """Raised when a name, title, email, or id collides with an existing record."""

class StorageError(ProjectTrackerError):
    """Raised when a JSON data file cannot be read or written safely."""
