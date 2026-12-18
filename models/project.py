"""Projects owned by a single user."""

from __future__ import annotations

from datetime import date, datetime

from dateutil.parser import ParserError, parse as parse_date

from utils.validators import require_positive_int, validate_description, validate_title


class Project:
    """A project belonging to one user and containing many tasks.

    owner_id points at a User. Tasks point back at this project through
    project_id, which keeps the user-to-project and project-to-task
    relationships one-to-many.
    """

    _id_counter = 1

    def __init__(
        self,
        title: str,
        owner_id: int,
        description: str = "",
        due_date: date | datetime | str | None = None,
        project_id: int | None = None,
    ) -> None:
        """Validate fields, then assign an id.

        Args:
            title: Unique project title used by CLI lookup.
            owner_id: Id of the user who owns the project.
            description: Optional longer description.
            due_date: A date, datetime, or text python-dateutil can parse.
            project_id: Existing id when rebuilding a project from JSON.
        """
        self.title = title
        self.owner_id = owner_id
        self.description = description
        self.due_date = due_date
        self._id = self._allocate_id(project_id)

    @property
    def id(self) -> int:
        """Return the permanent project id."""
        return self._id

    @property
    def title(self) -> str:
        """Return the project title."""
        return self._title

    @title.setter
    def title(self, value: str) -> None:
        """Set a non-empty title."""
        self._title = validate_title(value)

    @property
    def owner_id(self) -> int:
        """Return the id of the user who owns this project."""
        return self._owner_id

    @owner_id.setter
    def owner_id(self, value: int) -> None:
        """Set the owning user id."""
        self._owner_id = require_positive_int(value, "Owner id")

    @property
    def description(self) -> str:
        """Return the project description, which may be empty."""
        return self._description

    @description.setter
    def description(self, value: str | None) -> None:
        """Set the description, treating None as an empty string."""
        self._description = validate_description(value)

    @property
    def due_date(self) -> date | None:
        """Return the due date, or None when the project has no deadline."""
        return self._due_date

    @due_date.setter
    def due_date(self, value: date | datetime | str | None) -> None:
        """Parse and store a due date.

        Strings are parsed with python-dateutil so commands can accept
        ISO dates and common written dates such as 'Dec 31, 2026'.
        """
        if value is None or value == "":
            self._due_date = None
            return
        if isinstance(value, datetime):
            self._due_date = value.date()
            return
        if isinstance(value, date):
            self._due_date = value
            return
        if not isinstance(value, str):
            raise ValueError("Due date must be a date or a date string")
        text = value.strip()
        if not text:
            self._due_date = None
            return
        try:
            parsed = parse_date(text, fuzzy=False)
        except (ParserError, ValueError, OverflowError, TypeError) as exc:
            raise ValueError(f"Invalid due date: {value}") from exc
        self._due_date = parsed.date()

    @property
    def is_overdue(self) -> bool:
        """Return True when the due date is before today."""
        if self.due_date is None:
            return False
        return self.due_date < date.today()

    @classmethod
    def _allocate_id(cls, explicit: int | None) -> int:
        """Return a new id, or keep an existing one and move the counter past it.

        Args:
            explicit: Stored id, or None when creating a project in the CLI.

        Returns:
            The id that should be stored on the instance.
        """
        if explicit is None:
            allocated = cls._id_counter
            cls._id_counter += 1
            return allocated
        number = require_positive_int(explicit, "Project id")
        if number >= cls._id_counter:
            cls._id_counter = number + 1
        return number

    @classmethod
    def reset_id_counter(cls) -> None:
        """Reset the id counter. Tests use this to isolate cases."""
        cls._id_counter = 1

    @classmethod
    def sync_id_counter(cls, projects: list[Project]) -> None:
        """Move the counter past the largest id in a loaded collection.

        Args:
            projects: Projects reconstructed from storage.
        """
        highest = max((project.id for project in projects), default=0)
        if highest >= cls._id_counter:
            cls._id_counter = highest + 1

    @classmethod
    def create(
        cls,
        title: str,
        owner_id: int,
        description: str = "",
        due_date: date | datetime | str | None = None,
    ) -> Project:
        """Create a project and assign the next id.

        Args:
            title: Project title.
            owner_id: Owning user's id.
            description: Optional description.
            due_date: Optional deadline.

        Returns:
            The new project.
        """
        return cls(title, owner_id, description=description, due_date=due_date)

    @classmethod
    def collection_from_dicts(cls, payload: list[dict]) -> list[Project]:
        """Rebuild a project collection from serialized records.

        Args:
            payload: List of dictionaries produced by to_dict.

        Returns:
            Project instances in the same order as payload.
        """
        if not isinstance(payload, list):
            raise TypeError("Project collection must be a list")
        return [cls.from_dict(item) for item in payload]

    @classmethod
    def from_dict(cls, data: dict) -> Project:
        """Create one project from a serialized dictionary.

        Args:
            data: Mapping with id, title, owner_id, and optional details.

        Returns:
            A project that keeps the stored id.
        """
        if not isinstance(data, dict):
            raise TypeError("Project record must be an object")
        try:
            project_id = data["id"]
            title = data["title"]
            owner_id = data["owner_id"]
        except KeyError as exc:
            raise ValueError("Project record is missing id, title, or owner_id") from exc
        return cls(
            title,
            owner_id,
            description=data.get("description", ""),
            due_date=data.get("due_date"),
            project_id=project_id,
        )

    def to_dict(self) -> dict:
        """Serialize this project to a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "due_date": self.due_date.isoformat() if self.due_date else None,
            "owner_id": self.owner_id,
        }

    def tasks_for(self, tasks: list) -> list:
        """Return tasks that belong to this project.

        This is the project side of the one-to-many project-to-task relationship.

        Args:
            tasks: Tasks to filter.

        Returns:
            Tasks whose project_id matches this project.
        """
        return [task for task in tasks if task.project_id == self.id]

    def contributor_ids(self, tasks: list) -> list[int]:
        """Return unique user ids contributing to this project's tasks.

        Projects reach users through their tasks. A user can contribute to
        tasks on several projects, and a project can involve several users.

        Args:
            tasks: Tasks to inspect. Tasks for other projects are ignored.

        Returns:
            Contributor and assignee ids, in first-seen order.
        """
        found: list[int] = []
        for task in self.tasks_for(tasks):
            if task.assigned_to is not None and task.assigned_to not in found:
                found.append(task.assigned_to)
            for user_id in task.contributor_ids:
                if user_id not in found:
                    found.append(user_id)
        return found

    def __str__(self) -> str:
        """Return a one-line label with the title, id, and due date."""
        due = self.due_date.isoformat() if self.due_date else "no due date"
        return f"{self.title} (id {self.id}, {due})"

    def __repr__(self) -> str:
        """Return a developer-facing representation."""
        return (
            f"Project(id={self.id!r}, title={self.title!r}, "
            f"owner_id={self.owner_id!r}, due_date={self.due_date!r})"
        )
