"""User accounts that own projects and contribute to tasks."""

from __future__ import annotations

from models.person import Person


class User(Person):
    """A tracker account.

    Users own projects in a one-to-many relationship. They also connect to
    tasks in a many-to-many relationship through assignees and contributors.
    Ids come from the class-level counter unless a stored id is supplied.
    """

    _id_counter = 1

    def __init__(self, name: str, email: str | None = None, user_id: int | None = None) -> None:
        """Validate identity fields, then assign an id.

        Id allocation happens after validation so a rejected name or email
        does not consume the next id.

        Args:
            name: Unique display name used by CLI commands.
            email: Optional email address.
            user_id: Existing id when rebuilding a user from JSON.
        """
        super().__init__(name, email)
        self._id = self._allocate_id(user_id)

    @property
    def id(self) -> int:
        """Return the permanent user id."""
        return self._id

    @classmethod
    def _allocate_id(cls, explicit: int | None) -> int:
        """Return a new id, or keep an existing one and move the counter past it.

        Args:
            explicit: Stored id, or None when creating a user in the CLI.

        Returns:
            The id that should be stored on the instance.
        """
        if explicit is None:
            allocated = cls._id_counter
            cls._id_counter += 1
            return allocated
        number = int(explicit)
        if number < 1:
            raise ValueError("User id must be a positive integer")
        if number >= cls._id_counter:
            cls._id_counter = number + 1
        return number

    @classmethod
    def reset_id_counter(cls) -> None:
        """Reset the id counter. Tests use this to isolate cases."""
        cls._id_counter = 1

    @classmethod
    def sync_id_counter(cls, users: list[User]) -> None:
        """Move the counter past the largest id in a loaded collection.

        Args:
            users: Users reconstructed from storage.
        """
        highest = max((user.id for user in users), default=0)
        if highest >= cls._id_counter:
            cls._id_counter = highest + 1

    @classmethod
    def create(cls, name: str, email: str | None = None) -> User:
        """Create a user and assign the next id.

        Args:
            name: Display name.
            email: Optional email address.

        Returns:
            The new user.
        """
        return cls(name, email)

    @classmethod
    def collection_from_dicts(cls, payload: list[dict]) -> list[User]:
        """Rebuild a user collection from serialized records.

        Args:
            payload: List of dictionaries produced by to_dict.

        Returns:
            User instances in the same order as payload.
        """
        if not isinstance(payload, list):
            raise TypeError("User collection must be a list")
        return [cls.from_dict(item) for item in payload]

    @classmethod
    def from_dict(cls, data: dict) -> User:
        """Create one user from a serialized dictionary.

        Args:
            data: Mapping with id, name, and optional email.

        Returns:
            A user that keeps the stored id.
        """
        if not isinstance(data, dict):
            raise TypeError("User record must be an object")
        try:
            user_id = data["id"]
            name = data["name"]
        except KeyError as exc:
            raise ValueError("User record is missing id or name") from exc
        return cls(name, data.get("email"), user_id=user_id)

    def to_dict(self) -> dict:
        """Serialize this user to a JSON-compatible dictionary."""
        return {"id": self.id, "name": self.name, "email": self.email}

    def owned_projects(self, projects: list) -> list:
        """Return projects owned by this user.

        This is the user side of the one-to-many user-to-project relationship.
        The project list is passed in so the model does not depend on storage.

        Args:
            projects: Projects to filter.

        Returns:
            Projects whose owner_id matches this user.
        """
        return [project for project in projects if project.owner_id == self.id]

    def contributed_tasks(self, tasks: list) -> list:
        """Return tasks this user is assigned to or listed on as a contributor.

        This is the user side of the many-to-many relationship between users
        and tasks. A user may appear on many tasks, and a task may list many users.

        Args:
            tasks: Tasks to filter.

        Returns:
            Tasks linked to this user by assigned_to or contributor_ids.
        """
        return [
            task
            for task in tasks
            if task.assigned_to == self.id or self.id in task.contributor_ids
        ]

    def __str__(self) -> str:
        """Return a one-line label that includes the id."""
        return f"{super().__str__()} (id {self.id})"

    def __repr__(self) -> str:
        """Return a developer-facing representation."""
        return f"User(id={self.id!r}, name={self.name!r}, email={self.email!r})"
