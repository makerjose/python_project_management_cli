"""In-memory tracker that keeps users, projects, and tasks consistent."""

from __future__ import annotations

import logging

from models.project import Project
from models.task import Task
from models.user import User
from utils.errors import DuplicateError, NotFoundError, ProjectTrackerError, StorageError
from utils.storage import JsonStorage, resolve_data_dir
from utils.validators import validate_email, validate_name, validate_title

logger = logging.getLogger("project_cli")


class Tracker:
    """Application service for creating, querying, and updating tracker data.

    The class loads three JSON collections, checks relationships, and writes
    a collection back after each change.
    """

    def __init__(self, data_dir: str | None = None) -> None:
        """Load users, projects, and tasks from the data directory.

        Args:
            data_dir: Override for the JSON directory. None selects the default.

        Raises:
            StorageError: A data file is malformed or internally inconsistent.
        """
        self.storage = JsonStorage(resolve_data_dir(data_dir))
        self.users = self.storage.load_users()
        self.projects = self.storage.load_projects()
        self.tasks = self.storage.load_tasks()
        self._reindex()
        self._validate_loaded_data()
        self._warn_dangling_references()
        logger.debug(
            "Tracker ready with %d user(s), %d project(s), %d task(s) in %s",
            len(self.users),
            len(self.projects),
            len(self.tasks),
            self.storage.data_dir,
        )

    def add_user(self, name: str, email: str | None = None) -> User:
        """Create a user and save users.json.

        Args:
            name: Display name. Compared without case when checking duplicates.
            email: Optional email address.

        Returns:
            The created user.

        Raises:
            DuplicateError: The name or email is already taken.
            ValueError: The name or email is invalid.
        """
        cleaned = validate_name(name)
        normalized_email = validate_email(email)
        if cleaned.casefold() in self._users_by_name:
            raise DuplicateError(f"A user named '{cleaned}' already exists")
        if normalized_email and self._email_taken(normalized_email):
            raise DuplicateError(f"Email '{normalized_email}' is already in use")
        user = User.create(cleaned, normalized_email)
        self.users.append(user)
        self._reindex()
        self.storage.save_users(self.users)
        logger.info("Added user id=%s name=%s", user.id, user.name)
        return user

    def edit_user(
        self,
        name: str,
        new_name: str | None = None,
        email: str | None = None,
        clear_email: bool = False,
    ) -> User:
        """Update a user's name and email, then save.

        Args:
            name: Current user name.
            new_name: Replacement name, or None to leave it unchanged.
            email: Replacement email, or None to leave it unchanged.
            clear_email: Remove the stored email when True.

        Returns:
            The updated user.

        Raises:
            NotFoundError: No user has that name.
            DuplicateError: The new name or email belongs to someone else.
            ValueError: Both an email and clear_email were requested.
        """
        if email is not None and clear_email:
            raise ValueError("Pass only one of --email and --clear-email")
        user = self.get_user(name)
        if new_name is not None:
            cleaned = validate_name(new_name)
            existing = self._users_by_name.get(cleaned.casefold())
            if existing is not None and existing.id != user.id:
                raise DuplicateError(f"A user named '{cleaned}' already exists")
            user.name = cleaned
        if clear_email:
            user.email = None
        elif email is not None:
            normalized_email = validate_email(email)
            if normalized_email and self._email_taken(normalized_email, except_id=user.id):
                raise DuplicateError(f"Email '{normalized_email}' is already in use")
            user.email = normalized_email
        self._reindex()
        self.storage.save_users(self.users)
        logger.info("Updated user id=%s name=%s", user.id, user.name)
        return user

    def remove_user(self, name: str, cascade: bool = False) -> User:
        """Delete a user and detach that user from remaining tasks.

        Owned projects block deletion unless cascade is set. Cascading also
        deletes those projects and their tasks.

        Args:
            name: User name.
            cascade: Delete owned projects and their tasks when True.

        Returns:
            The removed user.

        Raises:
            NotFoundError: No user has that name.
            ProjectTrackerError: The user still owns projects and cascade is False.
        """
        user = self.get_user(name)
        owned = user.owned_projects(self.projects)
        if owned and not cascade:
            raise ProjectTrackerError(
                f"{user.name} owns {len(owned)} project(s). "
                "Pass --cascade to delete those projects and their tasks."
            )
        if cascade:
            owned_ids = {project.id for project in owned}
            self.tasks = [task for task in self.tasks if task.project_id not in owned_ids]
            self.projects = [project for project in self.projects if project.owner_id != user.id]
        for task in self.tasks:
            if task.assigned_to == user.id:
                task.assigned_to = None
            task.remove_contributor(user.id)
        self.users = [existing for existing in self.users if existing.id != user.id]
        self._reindex()
        self.storage.save_users(self.users)
        self.storage.save_projects(self.projects)
        self.storage.save_tasks(self.tasks)
        logger.info("Removed user id=%s name=%s cascade=%s", user.id, user.name, cascade)
        return user

    def list_users(self) -> list[User]:
        """Return all users ordered by id."""
        return sorted(self.users, key=lambda user: user.id)

    def get_user(self, name: str) -> User:
        """Find a user by name without regard to case.

        Args:
            name: Display name.

        Returns:
            The matching user.

        Raises:
            NotFoundError: No user has that name.
        """
        cleaned = validate_name(name)
        user = self._users_by_name.get(cleaned.casefold())
        if user is None:
            raise NotFoundError(f"No user named '{cleaned}'")
        return user

    def project_count(self, user: User) -> int:
        """Return how many projects this user owns.

        Args:
            user: User whose projects should be counted.
        """
        return len(user.owned_projects(self.projects))

    def add_project(
        self,
        user_name: str,
        title: str,
        description: str = "",
        due_date: str | None = None,
    ) -> Project:
        """Add a project owned by an existing user and save projects.json.

        Args:
            user_name: Owner's display name.
            title: Unique project title.
            description: Optional description.
            due_date: Optional due date text.

        Returns:
            The created project.

        Raises:
            NotFoundError: The user does not exist.
            DuplicateError: A project with that title already exists.
        """
        user = self.get_user(user_name)
        cleaned = validate_title(title)
        if cleaned.casefold() in self._projects_by_title:
            raise DuplicateError(f"A project named '{cleaned}' already exists")
        project = Project.create(cleaned, user.id, description=description, due_date=due_date)
        self.projects.append(project)
        self._reindex()
        self.storage.save_projects(self.projects)
        logger.info("Added project id=%s title=%s owner=%s", project.id, project.title, user.name)
        return project

    def edit_project(
        self,
        title: str,
        new_title: str | None = None,
        description: str | None = None,
        due_date: str | None = None,
        clear_due_date: bool = False,
        owner_name: str | None = None,
    ) -> Project:
        """Update project fields and save.

        Args:
            title: Current project title.
            new_title: Replacement title, or None to leave it unchanged.
            description: Replacement description, or None to leave it unchanged.
            due_date: Replacement due date, or None to leave it unchanged.
            clear_due_date: Remove the due date when True.
            owner_name: User who should become the owner, or None.

        Returns:
            The updated project.

        Raises:
            NotFoundError: The project or new owner does not exist.
            DuplicateError: The new title is already used.
            ValueError: Both a due date and clear_due_date were requested.
        """
        if due_date is not None and clear_due_date:
            raise ValueError("Pass only one of --due-date and --clear-due-date")
        project = self.get_project(title)
        if new_title is not None:
            cleaned = validate_title(new_title)
            existing = self._projects_by_title.get(cleaned.casefold())
            if existing is not None and existing.id != project.id:
                raise DuplicateError(f"A project named '{cleaned}' already exists")
            project.title = cleaned
        if description is not None:
            project.description = description
        if clear_due_date:
            project.due_date = None
        elif due_date is not None:
            project.due_date = due_date
        if owner_name is not None:
            project.owner_id = self.get_user(owner_name).id
        self._reindex()
        self.storage.save_projects(self.projects)
        logger.info("Updated project id=%s title=%s", project.id, project.title)
        return project

    def list_projects(self, user_name: str | None = None) -> list[Project]:
        """Return projects, optionally limited to one owner.

        Args:
            user_name: Owner name, or None for every project.

        Returns:
            Matching projects ordered by id.
        """
        projects = self.projects
        if user_name:
            projects = self.get_user(user_name).owned_projects(projects)
        return sorted(projects, key=lambda project: project.id)

    def search_projects(self, query: str, user_name: str | None = None) -> list[Project]:
        """Search project titles and descriptions.

        Args:
            query: Case-insensitive text that must appear in the title or description.
            user_name: When given, only that user's projects are searched.

        Returns:
            Matching projects ordered by id.

        Raises:
            ValueError: The query is blank.
            NotFoundError: The named user does not exist.
        """
        if not isinstance(query, str) or not query.strip():
            raise ValueError("Search query cannot be empty")
        needle = query.strip().casefold()
        projects: list[Project] = list(self.projects)
        if user_name:
            projects = self.get_user(user_name).owned_projects(projects)
        matches = [
            project
            for project in projects
            if needle in project.title.casefold() or needle in project.description.casefold()
        ]
        logger.debug("Search %r for user=%s matched %d project(s)", query, user_name, len(matches))
        return sorted(matches, key=lambda project: project.id)

    def get_project(self, title: str) -> Project:
        """Find a project by title without regard to case.

        Args:
            title: Project title.

        Returns:
            The matching project.

        Raises:
            NotFoundError: No project has that title.
        """
        cleaned = validate_title(title)
        project = self._projects_by_title.get(cleaned.casefold())
        if project is None:
            raise NotFoundError(f"No project named '{cleaned}'")
        return project

    def task_count(self, project: Project) -> int:
        """Return how many tasks belong to a project.

        Args:
            project: Project whose tasks should be counted.
        """
        return len(project.tasks_for(self.tasks))

    def add_task(
        self,
        project_title: str,
        title: str,
        assigned_to: str | None = None,
        contributors: list[str] | None = None,
        status: str = "pending",
    ) -> Task:
        """Add a task to a project and save tasks.json.

        Args:
            project_title: Project that will own the task.
            title: Task title, unique within that project.
            assigned_to: Optional primary assignee name.
            contributors: Optional contributor names.
            status: Initial status.

        Returns:
            The created task.

        Raises:
            NotFoundError: The project or a named user does not exist.
            DuplicateError: The project already has a task with that title.
        """
        project = self.get_project(project_title)
        cleaned = validate_title(title)
        if self._task_title_taken(project, cleaned):
            raise DuplicateError(f"Project '{project.title}' already has a task named '{cleaned}'")
        assignee_id = self.get_user(assigned_to).id if assigned_to else None
        contributor_ids = [self.get_user(name).id for name in (contributors or [])]
        task = Task.create(
            cleaned,
            project.id,
            status=status,
            assigned_to=assignee_id,
            contributor_ids=contributor_ids,
        )
        self.tasks.append(task)
        self._reindex()
        self.storage.save_tasks(self.tasks)
        logger.info("Added task id=%s title=%s project=%s", task.id, task.title, project.title)
        return task

    def update_task(
        self,
        task_id: int | None = None,
        project_title: str | None = None,
        task_title: str | None = None,
        new_title: str | None = None,
        status: str | None = None,
        assigned_to: str | None = None,
        clear_assignee: bool = False,
        contributors: list[str] | None = None,
    ) -> Task:
        """Update a task and save.

        Identify the task with task_id, or with a project title plus task title.

        Args:
            task_id: Task id, when known.
            project_title: Project title used with task_title.
            task_title: Current task title used with project_title.
            new_title: Replacement title.
            status: Replacement status.
            assigned_to: Replacement assignee name.
            clear_assignee: Clear the primary assignee when True.
            contributors: Replacement contributor names. None leaves them unchanged.

        Returns:
            The updated task.

        Raises:
            NotFoundError: The task, project, or user does not exist.
            DuplicateError: The new title collides inside the project.
            ValueError: The task cannot be identified, or assignee flags conflict.
        """
        if assigned_to is not None and clear_assignee:
            raise ValueError("Pass only one of --assigned-to and --clear-assignee")
        task = self._resolve_task(task_id, project_title, task_title)
        if new_title is not None:
            cleaned = validate_title(new_title)
            project = self._require_project_id(task.project_id)
            if self._task_title_taken(project, cleaned, except_id=task.id):
                raise DuplicateError(f"Project '{project.title}' already has a task named '{cleaned}'")
            task.title = cleaned
        if status is not None:
            task.status = status
        if clear_assignee:
            task.assigned_to = None
        elif assigned_to is not None:
            task.assigned_to = self.get_user(assigned_to).id
        if contributors is not None:
            task.contributor_ids = [self.get_user(name).id for name in contributors]
        self._reindex()
        self.storage.save_tasks(self.tasks)
        logger.info("Updated task id=%s title=%s status=%s", task.id, task.title, task.status)
        return task

    def complete_task(
        self,
        task_id: int | None = None,
        project_title: str | None = None,
        task_title: str | None = None,
    ) -> Task:
        """Mark a task complete and save.

        Args:
            task_id: Task id, when known.
            project_title: Project title used with task_title.
            task_title: Task title used with project_title.

        Returns:
            The completed task.
        """
        task = self._resolve_task(task_id, project_title, task_title)
        task.complete()
        self.storage.save_tasks(self.tasks)
        logger.info("Completed task id=%s title=%s", task.id, task.title)
        return task

    def assign_task(self, task_id: int, user_name: str, as_contributor: bool = False) -> Task:
        """Set a task's assignee or add a contributor, then save.

        Args:
            task_id: Task id.
            user_name: User to link to the task.
            as_contributor: Add a contributor when True. Otherwise set assigned_to.

        Returns:
            The updated task.
        """
        task = self.get_task(task_id)
        user = self.get_user(user_name)
        if as_contributor:
            task.add_contributor(user.id)
            logger.info("Added contributor user=%s on task id=%s", user.name, task.id)
        else:
            task.assigned_to = user.id
            logger.info("Assigned user=%s to task id=%s", user.name, task.id)
        self.storage.save_tasks(self.tasks)
        return task

    def remove_task(
        self,
        task_id: int | None = None,
        project_title: str | None = None,
        task_title: str | None = None,
    ) -> Task:
        """Delete a task and save.

        Args:
            task_id: Task id, when known.
            project_title: Project title used with task_title.
            task_title: Task title used with project_title.

        Returns:
            The removed task.
        """
        task = self._resolve_task(task_id, project_title, task_title)
        self.tasks = [existing for existing in self.tasks if existing.id != task.id]
        self._reindex()
        self.storage.save_tasks(self.tasks)
        logger.info("Removed task id=%s title=%s", task.id, task.title)
        return task

    def list_tasks(self, project_title: str | None = None, user_name: str | None = None) -> list[Task]:
        """Return tasks, optionally filtered by project and involved user.

        A user filter includes tasks where that user is the assignee or a contributor.

        Args:
            project_title: Project title, or None for every project.
            user_name: User name, or None for every user.

        Returns:
            Matching tasks ordered by id.
        """
        tasks: list[Task] = list(self.tasks)
        if project_title:
            tasks = self.get_project(project_title).tasks_for(tasks)
        if user_name:
            tasks = self.get_user(user_name).contributed_tasks(tasks)
        return sorted(tasks, key=lambda task: task.id)

    def get_task(self, task_id: int) -> Task:
        """Find a task by id.

        Args:
            task_id: Task id.

        Returns:
            The matching task.

        Raises:
            NotFoundError: No task has that id.
            ValueError: The id is not a positive integer.
        """
        try:
            number = int(task_id)
        except (TypeError, ValueError) as exc:
            raise ValueError("Task id must be an integer") from exc
        task = self._tasks_by_id.get(number)
        if task is None:
            raise NotFoundError(f"No task with id {task_id}")
        return task

    def user_name(self, user_id: int | None) -> str:
        """Return a user's name for an id, or a dash when it is missing.

        Args:
            user_id: User id, or None.
        """
        if user_id is None:
            return "-"
        user = self._users_by_id.get(user_id)
        if user is None:
            logger.warning("Missing user id %s while formatting output", user_id)
            return f"unknown user {user_id}"
        return user.name

    def project_title(self, project_id: int) -> str:
        """Return a project's title for an id.

        Args:
            project_id: Project id.
        """
        project = self._projects_by_id.get(project_id)
        if project is None:
            logger.warning("Missing project id %s while formatting output", project_id)
            return f"unknown project {project_id}"
        return project.title

    def _resolve_task(
        self,
        task_id: int | None,
        project_title: str | None,
        task_title: str | None,
    ) -> Task:
        """Find a task by id or by a unique project-and-title pair.

        Args:
            task_id: Task id, if the caller has one.
            project_title: Project title used with task_title.
            task_title: Task title used with project_title.

        Returns:
            The matching task.

        Raises:
            ValueError: The caller did not provide enough information, or the title matches twice.
            NotFoundError: Nothing matches.
        """
        if task_id is not None:
            return self.get_task(task_id)
        if not project_title or not task_title:
            raise ValueError("Provide --id, or both --project and --title")
        project = self.get_project(project_title)
        cleaned = validate_title(task_title)
        matches = [
            task
            for task in project.tasks_for(self.tasks)
            if task.title.casefold() == cleaned.casefold()
        ]
        if not matches:
            raise NotFoundError(f"Project '{project.title}' has no task named '{cleaned}'")
        if len(matches) > 1:
            raise ProjectTrackerError("Multiple tasks share that title. Pass --id instead.")
        return matches[0]

    def _task_title_taken(self, project: Project, title: str, except_id: int | None = None) -> bool:
        """Return True when a project already has a task with this title.

        Args:
            project: Project to inspect.
            title: Title that has already been validated.
            except_id: Task id that is allowed to keep the title.
        """
        for task in project.tasks_for(self.tasks):
            if except_id is not None and task.id == except_id:
                continue
            if task.title.casefold() == title.casefold():
                return True
        return False

    def _require_project_id(self, project_id: int) -> Project:
        """Return the project for an id or raise NotFoundError.

        Args:
            project_id: Project id stored on a task.
        """
        project = self._projects_by_id.get(project_id)
        if project is None:
            raise NotFoundError(f"No project with id {project_id}")
        return project

    def _email_taken(self, email: str, except_id: int | None = None) -> bool:
        """Return True when another user already uses this email.

        Args:
            email: Email address to compare without case.
            except_id: User id that is allowed to keep the address.
        """
        for user in self.users:
            if except_id is not None and user.id == except_id:
                continue
            if user.email and user.email.casefold() == email.casefold():
                return True
        return False

    def _reindex(self) -> None:
        """Rebuild name and id lookups after a collection changes."""
        self._users_by_id = {user.id: user for user in self.users}
        self._users_by_name = {user.name.casefold(): user for user in self.users}
        self._projects_by_id = {project.id: project for project in self.projects}
        self._projects_by_title = {project.title.casefold(): project for project in self.projects}
        self._tasks_by_id = {task.id: task for task in self.tasks}

    def _validate_loaded_data(self) -> None:
        """Reject loaded files that would make name lookup ambiguous.

        Raises:
            StorageError: Names, emails, titles, or task titles are duplicated.
        """
        self._reject_duplicate_keys(
            [user.name.casefold() for user in self.users],
            "users.json contains duplicate user names",
        )
        emails = [user.email.casefold() for user in self.users if user.email]
        self._reject_duplicate_keys(emails, "users.json contains duplicate email addresses")
        self._reject_duplicate_keys(
            [project.title.casefold() for project in self.projects],
            "projects.json contains duplicate project titles",
        )
        task_keys = [(task.project_id, task.title.casefold()) for task in self.tasks]
        if len(task_keys) != len(set(task_keys)):
            raise StorageError("tasks.json contains duplicate task titles within a project")

    def _warn_dangling_references(self) -> None:
        """Log relationships that point at missing users or projects."""
        user_ids = set(self._users_by_id)
        project_ids = set(self._projects_by_id)
        for project in self.projects:
            if project.owner_id not in user_ids:
                logger.warning("Project %s references missing owner %s", project.id, project.owner_id)
        for task in self.tasks:
            if task.project_id not in project_ids:
                logger.warning("Task %s references missing project %s", task.id, task.project_id)
            if task.assigned_to is not None and task.assigned_to not in user_ids:
                logger.warning("Task %s references missing assignee %s", task.id, task.assigned_to)
            for user_id in task.contributor_ids:
                if user_id not in user_ids:
                    logger.warning("Task %s references missing contributor %s", task.id, user_id)

    @staticmethod
    def _reject_duplicate_keys(values: list[str], message: str) -> None:
        """Raise StorageError when a list of lookup keys is not unique.

        Args:
            values: Keys that must be unique.
            message: Error text raised when a key repeats.
        """
        if len(values) != len(set(values)):
            raise StorageError(message)
