"""Tasks that belong to one project and can involve several users."""

from __future__ import annotations

from utils.validators import require_positive_int, validate_title


class Task:
    """A unit of work on a project.

    Each task belongs to one project. Users relate to tasks in two ways:
    assigned_to is the primary assignee, and contributor_ids is the
    many-to-many list of contributing users.
    """

    _id_counter = 1
    VALID_STATUSES = ("pending", "in_progress", "complete")
    _STATUS_ALIASES = {
        "completed": "complete",
        "done": "complete",
        "inprogress": "in_progress",
        "in_progress": "in_progress",
        "in-progress": "in_progress",
    }

    def __init__(
        self,
        title: str,
        project_id: int,
        status: str = "pending",
        assigned_to: int | None = None,
        contributor_ids: list[int] | None = None,
        task_id: int | None = None,
    ) -> None:
        """Validate fields, then assign an id.

        Args:
            title: Task title. Unique within its project at the tracker layer.
            project_id: Id of the project that owns this task.
            status: pending, in_progress, or complete.
            assigned_to: Optional primary assignee user id.
            contributor_ids: User ids linked to this task.
            task_id: Existing id when rebuilding a task from JSON.
        """
        self.title = title
        self.project_id = project_id
        self._contributor_ids: list[int] = []
        self._assigned_to: int | None = None
        self.status = status
        self.contributor_ids = list(contributor_ids or [])
        self.assigned_to = assigned_to
        self._id = self._allocate_id(task_id)

    @property
    def id(self) -> int:
        """Return the permanent task id."""
        return self._id

    @property
    def title(self) -> str:
        """Return the task title."""
        return self._title

    @title.setter
    def title(self, value: str) -> None:
        """Set a non-empty title."""
        self._title = validate_title(value)

    @property
    def project_id(self) -> int:
        """Return the id of the project this task belongs to."""
        return self._project_id

    @project_id.setter
    def project_id(self, value: int) -> None:
        """Set the owning project id."""
        self._project_id = require_positive_int(value, "Project id")

    @property
    def status(self) -> str:
        """Return the workflow status."""
        return self._status

    @status.setter
    def status(self, value: str) -> None:
        """Set the status after normalizing aliases such as 'done'."""
        if not isinstance(value, str):
            raise ValueError("Status must be a string")
        normalized = value.strip().lower().replace(" ", "_")
        normalized = self._STATUS_ALIASES.get(normalized, normalized)
        if normalized not in self.VALID_STATUSES:
            allowed = ", ".join(self.VALID_STATUSES)
            raise ValueError(f"Status must be one of: {allowed}")
        self._status = normalized

    @property
    def assigned_to(self) -> int | None:
        """Return the primary assignee's user id, or None."""
        return self._assigned_to

    @assigned_to.setter
    def assigned_to(self, value: int | None) -> None:
        """Set or clear the primary assignee."""
        if value is None or value == "":
            self._assigned_to = None
            return
        self._assigned_to = require_positive_int(value, "Assignee id")

    @property
    def contributor_ids(self) -> tuple[int, ...]:
        """Return contributor user ids.

        The tuple is a copy of the stored list, so callers cannot change the
        relationship without add_contributor or the setter.
        """
        return tuple(self._contributor_ids)

    @contributor_ids.setter
    def contributor_ids(self, values: list[int] | tuple[int, ...]) -> None:
        """Replace contributors with a unique list of user ids."""
        if isinstance(values, (str, bytes)) or not isinstance(values, (list, tuple)):
            raise ValueError("Contributors must be a list of user ids")
        cleaned: list[int] = []
        for value in values:
            user_id = require_positive_int(value, "Contributor id")
            if user_id not in cleaned:
                cleaned.append(user_id)
        self._contributor_ids = cleaned

    def add_contributor(self, user_id: int) -> None:
        """Add a user to the contributor list when they are not already on it.

        Args:
            user_id: User id to attach. This records the many-to-many link.
        """
        coerced = require_positive_int(user_id, "Contributor id")
        if coerced not in self._contributor_ids:
            self._contributor_ids.append(coerced)

    def remove_contributor(self, user_id: int) -> None:
        """Remove a user from the contributor list.

        Args:
            user_id: User id to detach. Missing ids are ignored.
        """
        coerced = require_positive_int(user_id, "Contributor id")
        self._contributor_ids = [existing for existing in self._contributor_ids if existing != coerced]

    def complete(self) -> None:
        """Mark this task complete."""
        self.status = "complete"

    def contributors(self, users: list) -> list:
        """Resolve contributor ids to user objects.

        Unknown ids are skipped so a stale link does not crash display code.

        Args:
            users: Users that might match contributor_ids.

        Returns:
            Matching users in contributor list order.
        """
        by_id = {user.id: user for user in users}
        return [by_id[user_id] for user_id in self.contributor_ids if user_id in by_id]

    @classmethod
    def _allocate_id(cls, explicit: int | None) -> int:
        """Return a new id, or keep an existing one and move the counter past it.

        Args:
            explicit: Stored id, or None when creating a task in the CLI.

        Returns:
            The id that should be stored on the instance.
        """
        if explicit is None:
            allocated = cls._id_counter
            cls._id_counter += 1
            return allocated
        number = require_positive_int(explicit, "Task id")
        if number >= cls._id_counter:
            cls._id_counter = number + 1
        return number

    @classmethod
    def reset_id_counter(cls) -> None:
        """Reset the id counter. Tests use this to isolate cases."""
        cls._id_counter = 1

    @classmethod
    def sync_id_counter(cls, tasks: list[Task]) -> None:
        """Move the counter past the largest id in a loaded collection.

        Args:
            tasks: Tasks reconstructed from storage.
        """
        highest = max((task.id for task in tasks), default=0)
        if highest >= cls._id_counter:
            cls._id_counter = highest + 1

    @classmethod
    def create(
        cls,
        title: str,
        project_id: int,
        status: str = "pending",
        assigned_to: int | None = None,
        contributor_ids: list[int] | None = None,
    ) -> Task:
        """Create a task and assign the next id.

        Args:
            title: Task title.
            project_id: Owning project's id.
            status: Initial status. Defaults to pending.
            assigned_to: Optional assignee id.
            contributor_ids: Optional contributor ids.

        Returns:
            The new task.
        """
        return cls(
            title,
            project_id,
            status=status,
            assigned_to=assigned_to,
            contributor_ids=contributor_ids,
        )

    @classmethod
    def collection_from_dicts(cls, payload: list[dict]) -> list[Task]:
        """Rebuild a task collection from serialized records.

        Args:
            payload: List of dictionaries produced by to_dict.

        Returns:
            Task instances in the same order as payload.
        """
        if not isinstance(payload, list):
            raise TypeError("Task collection must be a list")
        return [cls.from_dict(item) for item in payload]

    @classmethod
    def from_dict(cls, data: dict) -> Task:
        """Create one task from a serialized dictionary.

        Args:
            data: Mapping with id, title, project_id, and optional details.

        Returns:
            A task that keeps the stored id.
        """
        if not isinstance(data, dict):
            raise TypeError("Task record must be an object")
        try:
            task_id = data["id"]
            title = data["title"]
            project_id = data["project_id"]
        except KeyError as exc:
            raise ValueError("Task record is missing id, title, or project_id") from exc
        return cls(
            title,
            project_id,
            status=data.get("status", "pending"),
            assigned_to=data.get("assigned_to"),
            contributor_ids=data.get("contributor_ids") or [],
            task_id=task_id,
        )

    def to_dict(self) -> dict:
        """Serialize this task to a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "title": self.title,
            "status": self.status,
            "assigned_to": self.assigned_to,
            "project_id": self.project_id,
            "contributor_ids": list(self.contributor_ids),
        }

    def __str__(self) -> str:
        """Return a one-line label with the title, status, and id."""
        return f"{self.title} [{self.status}] (id {self.id})"

    def __repr__(self) -> str:
        """Return a developer-facing representation."""
        return (
            f"Task(id={self.id!r}, title={self.title!r}, status={self.status!r}, "
            f"project_id={self.project_id!r}, assigned_to={self.assigned_to!r})"
        )
