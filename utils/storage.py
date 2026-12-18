"""JSON persistence for users, projects, and tasks."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from models.project import Project
from models.task import Task
from models.user import User
from utils.errors import StorageError

logger = logging.getLogger("project_cli")


def resolve_data_dir(data_dir: str | os.PathLike[str] | None = None) -> Path:
    """Choose the directory that holds the JSON data files.

    The explicit argument wins, then the PROJECT_DATA_DIR environment
    variable, then the data directory next to the application.

    Args:
        data_dir: Path passed with --data-dir, or None.

    Returns:
        An absolute directory path. The directory does not have to exist yet.
    """
    if data_dir:
        return Path(data_dir).expanduser().resolve()
    env_dir = os.environ.get("PROJECT_DATA_DIR")
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    return Path(__file__).resolve().parents[1] / "data"


class JsonStorage:
    """Load and save tracker collections as JSON files.

    Missing files are treated as empty collections. Malformed JSON and
    records that do not match the model constructors raise StorageError.
    """

    USERS_FILE = "users.json"
    PROJECTS_FILE = "projects.json"
    TASKS_FILE = "tasks.json"

    def __init__(self, data_dir: str | os.PathLike[str]) -> None:
        """Point storage at a directory.

        Args:
            data_dir: Directory that contains, or will contain, the JSON files.
        """
        self.data_dir = Path(data_dir)

    def load_users(self) -> list[User]:
        """Load users from users.json.

        Returns:
            The stored users. An absent file yields an empty list.

        Raises:
            StorageError: The file is unreadable, malformed, or has invalid records.
        """
        payload = self._read_list(self.USERS_FILE)
        try:
            users = User.collection_from_dicts(payload)
        except (KeyError, TypeError, ValueError) as exc:
            raise StorageError(f"{self.USERS_FILE} contains invalid user records: {exc}") from exc
        self._reject_duplicate_ids(users, "user")
        User.sync_id_counter(users)
        logger.debug("Loaded %d user(s) from %s", len(users), self.data_dir / self.USERS_FILE)
        return users

    def load_projects(self) -> list[Project]:
        """Load projects from projects.json.

        Returns:
            The stored projects. An absent file yields an empty list.

        Raises:
            StorageError: The file is unreadable, malformed, or has invalid records.
        """
        payload = self._read_list(self.PROJECTS_FILE)
        try:
            projects = Project.collection_from_dicts(payload)
        except (KeyError, TypeError, ValueError) as exc:
            raise StorageError(f"{self.PROJECTS_FILE} contains invalid project records: {exc}") from exc
        self._reject_duplicate_ids(projects, "project")
        Project.sync_id_counter(projects)
        logger.debug("Loaded %d project(s)", len(projects))
        return projects

    def load_tasks(self) -> list[Task]:
        """Load tasks from tasks.json.

        Returns:
            The stored tasks. An absent file yields an empty list.

        Raises:
            StorageError: The file is unreadable, malformed, or has invalid records.
        """
        payload = self._read_list(self.TASKS_FILE)
        try:
            tasks = Task.collection_from_dicts(payload)
        except (KeyError, TypeError, ValueError) as exc:
            raise StorageError(f"{self.TASKS_FILE} contains invalid task records: {exc}") from exc
        self._reject_duplicate_ids(tasks, "task")
        Task.sync_id_counter(tasks)
        logger.debug("Loaded %d task(s)", len(tasks))
        return tasks

    def save_users(self, users: list[User]) -> None:
        """Write users to users.json.

        Args:
            users: Full user collection to store.
        """
        self._write_list(self.USERS_FILE, [user.to_dict() for user in users])

    def save_projects(self, projects: list[Project]) -> None:
        """Write projects to projects.json.

        Args:
            projects: Full project collection to store.
        """
        self._write_list(self.PROJECTS_FILE, [project.to_dict() for project in projects])

    def save_tasks(self, tasks: list[Task]) -> None:
        """Write tasks to tasks.json.

        Args:
            tasks: Full task collection to store.
        """
        self._write_list(self.TASKS_FILE, [task.to_dict() for task in tasks])

    def _read_list(self, filename: str) -> list:
        """Return the JSON list in filename, or an empty list when it is absent.

        Args:
            filename: File name inside the data directory.

        Returns:
            The decoded list.

        Raises:
            StorageError: The file cannot be read, is not JSON, or is not a list.
        """
        path = self.data_dir / filename
        if not path.exists():
            logger.debug("Data file missing, using an empty collection: %s", path)
            return []
        try:
            with path.open(encoding="utf-8") as handle:
                payload = json.load(handle)
        except json.JSONDecodeError as exc:
            logger.debug("Malformed JSON in %s", path, exc_info=True)
            raise StorageError(
                f"{filename} contains malformed JSON ({exc.msg} at line {exc.lineno})"
            ) from exc
        except OSError as exc:
            logger.debug("Could not read %s", path, exc_info=True)
            raise StorageError(f"Could not read {filename}: {exc}") from exc
        if not isinstance(payload, list):
            raise StorageError(f"{filename} must contain a JSON list")
        return payload

    def _write_list(self, filename: str, payload: list) -> None:
        """Atomically replace filename with a JSON list.

        A temporary file is written first and then renamed, so a crash during
        writing does not leave a half-written data file in place.

        Args:
            filename: File name inside the data directory.
            payload: JSON-compatible list.

        Raises:
            StorageError: The directory or file cannot be written.
        """
        path = self.data_dir / filename
        temporary = path.with_suffix(path.suffix + ".tmp")
        try:
            self.data_dir.mkdir(parents=True, exist_ok=True)
            with temporary.open("w", encoding="utf-8") as handle:
                json.dump(payload, handle, indent=2)
                handle.write("\n")
            temporary.replace(path)
        except OSError as exc:
            logger.debug("Could not write %s", path, exc_info=True)
            raise StorageError(f"Could not write {filename}: {exc}") from exc
        finally:
            if temporary.exists():
                try:
                    temporary.unlink()
                except OSError:
                    logger.debug("Could not remove temporary file %s", temporary, exc_info=True)
        logger.debug("Saved %d record(s) to %s", len(payload), path)

    @staticmethod
    def _reject_duplicate_ids(records: list, label: str) -> None:
        """Raise StorageError when two loaded records share an id.

        Args:
            records: Model instances that expose an id attribute.
            label: Singular noun used in the error message.
        """
        seen: set[int] = set()
        for record in records:
            if record.id in seen:
                raise StorageError(f"Duplicate {label} id {record.id}")
            seen.add(record.id)
