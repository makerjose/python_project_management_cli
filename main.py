#!/usr/bin/env python3
"""Command-line entry point for the project tracker.

Run `python main.py --help` to list commands. Global options such as
`--data-dir` and `--verbose` belong after the command name.
"""

from __future__ import annotations

import argparse
import logging
import sys

from utils.display import (
    print_error,
    print_project_detail,
    print_projects,
    print_success,
    print_tasks,
    print_user_detail,
    print_users,
)
from utils.errors import ProjectTrackerError
from utils.storage import resolve_data_dir
from utils.tracker import Tracker
from utils.validators import split_names

logger = logging.getLogger("project_cli")


def build_parser() -> argparse.ArgumentParser:
    """Build the argparse parser and register every subcommand.

    Returns:
        A parser whose parsed args include a func attribute for the chosen command.
    """
    parser = argparse.ArgumentParser(
        prog="python main.py",
        description=(
            "Manage users, projects, and tasks from the terminal.\n"
            "Records are stored as JSON in the data directory.\n\n"
            "Examples:\n"
            '  python main.py add-user --name "Alex" --email "alex@example.com"\n'
            '  python main.py add-project --user "Alex" --title "CLI Tool"\n'
            '  python main.py add-task --project "CLI Tool" --title "Implement add-task"\n'
            '  python main.py list-projects --user "Alex"\n'
            '  python main.py search-projects --user "Alex" --query "CLI"\n'
            '  python main.py complete-task --project "CLI Tool" --title "Implement add-task"'
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    commands = parser.add_subparsers(dest="command", required=True)

    add_user = commands.add_parser("add-user", parents=[_common_parser()], help="Create a user")
    add_user.add_argument("--name", required=True, help="Display name")
    add_user.add_argument("--email", default=None, help="Email address")
    add_user.set_defaults(func=command_add_user)

    list_users = commands.add_parser("list-users", parents=[_common_parser()], help="List users")
    list_users.set_defaults(func=command_list_users)

    show_user = commands.add_parser(
        "show-user",
        parents=[_common_parser()],
        help="Show one user, their projects, and their tasks",
    )
    show_user.add_argument("--name", required=True, help="User name")
    show_user.set_defaults(func=command_show_user)

    edit_user = commands.add_parser("edit-user", parents=[_common_parser()], help="Update a user")
    edit_user.add_argument("--name", required=True, help="Current user name")
    edit_user.add_argument("--new-name", default=None, help="Replacement name")
    edit_user.add_argument("--email", default=None, help="Replacement email")
    edit_user.add_argument("--clear-email", action="store_true", help="Remove the email address")
    edit_user.set_defaults(func=command_edit_user)

    remove_user = commands.add_parser("remove-user", parents=[_common_parser()], help="Delete a user")
    remove_user.add_argument("--name", required=True, help="User name")
    remove_user.add_argument(
        "--cascade",
        action="store_true",
        help="Also delete projects owned by the user and those projects' tasks",
    )
    remove_user.set_defaults(func=command_remove_user)

    add_project = commands.add_parser("add-project", parents=[_common_parser()], help="Add a project for a user")
    add_project.add_argument("--user", required=True, help="Owner's name")
    add_project.add_argument("--title", required=True, help="Project title")
    add_project.add_argument("--description", default="", help="Project description")
    add_project.add_argument("--due-date", default=None, help="Due date, such as 2026-12-31")
    add_project.set_defaults(func=command_add_project)

    list_projects = commands.add_parser(
        "list-projects",
        parents=[_common_parser()],
        help="List projects, optionally for one user",
    )
    list_projects.add_argument("--user", default=None, help="Only show projects owned by this user")
    list_projects.set_defaults(func=command_list_projects)

    search_projects = commands.add_parser(
        "search-projects",
        parents=[_common_parser()],
        help="Search project titles and descriptions",
    )
    search_projects.add_argument("--query", required=True, help="Text to find")
    search_projects.add_argument("--user", default=None, help="Limit the search to this user's projects")
    search_projects.set_defaults(func=command_search_projects)

    show_project = commands.add_parser(
        "show-project",
        parents=[_common_parser()],
        help="Show a project and its tasks",
    )
    show_project.add_argument("--title", required=True, help="Project title")
    show_project.set_defaults(func=command_show_project)

    edit_project = commands.add_parser("edit-project", parents=[_common_parser()], help="Update a project")
    edit_project.add_argument("--title", required=True, help="Current project title")
    edit_project.add_argument("--new-title", default=None, help="Replacement title")
    edit_project.add_argument("--description", default=None, help="Replacement description")
    edit_project.add_argument("--due-date", default=None, help="Replacement due date")
    edit_project.add_argument("--clear-due-date", action="store_true", help="Remove the due date")
    edit_project.add_argument("--user", default=None, help="New owner's name")
    edit_project.set_defaults(func=command_edit_project)

    add_task = commands.add_parser("add-task", parents=[_common_parser()], help="Add a task to a project")
    add_task.add_argument("--project", required=True, help="Project title")
    add_task.add_argument("--title", required=True, help="Task title")
    add_task.add_argument("--assigned-to", default=None, help="Primary assignee's name")
    add_task.add_argument(
        "--contributors",
        default=None,
        help="Comma-separated contributor names",
    )
    add_task.add_argument(
        "--status",
        default="pending",
        choices=["pending", "in_progress", "complete"],
        help="Initial status",
    )
    add_task.set_defaults(func=command_add_task)

    list_tasks = commands.add_parser("list-tasks", parents=[_common_parser()], help="List tasks")
    list_tasks.add_argument("--project", default=None, help="Only show tasks on this project")
    list_tasks.add_argument(
        "--user",
        default=None,
        help="Only show tasks where this user is the assignee or a contributor",
    )
    list_tasks.set_defaults(func=command_list_tasks)

    complete_task = commands.add_parser("complete-task", parents=[_common_parser()], help="Mark a task complete")
    _add_task_lookup_arguments(complete_task)
    complete_task.set_defaults(func=command_complete_task)

    update_task = commands.add_parser("update-task", parents=[_common_parser()], help="Edit a task")
    _add_task_lookup_arguments(update_task)
    update_task.add_argument("--new-title", default=None, help="Replacement title")
    update_task.add_argument(
        "--status",
        default=None,
        choices=["pending", "in_progress", "complete"],
        help="Replacement status",
    )
    update_task.add_argument("--assigned-to", default=None, help="Replacement assignee")
    update_task.add_argument("--clear-assignee", action="store_true", help="Remove the assignee")
    update_task.add_argument(
        "--contributors",
        default=None,
        help="Comma-separated contributor names that replace the current list",
    )
    update_task.set_defaults(func=command_update_task)

    assign_task = commands.add_parser(
        "assign-task",
        parents=[_common_parser()],
        help="Set a task assignee or add a contributor",
    )
    assign_task.add_argument("--id", required=True, type=int, help="Task id")
    assign_task.add_argument("--user", required=True, help="User name")
    assign_task.add_argument(
        "--as-contributor",
        action="store_true",
        help="Add the user as a contributor instead of changing the assignee",
    )
    assign_task.set_defaults(func=command_assign_task)

    remove_task = commands.add_parser("remove-task", parents=[_common_parser()], help="Delete a task")
    _add_task_lookup_arguments(remove_task)
    remove_task.set_defaults(func=command_remove_task)

    return parser


def command_add_user(args: argparse.Namespace) -> None:
    """Handle add-user."""
    user = _tracker(args).add_user(args.name, args.email)
    print_success(f"Added user {user}")


def command_list_users(args: argparse.Namespace) -> None:
    """Handle list-users."""
    tracker = _tracker(args)
    users = tracker.list_users()
    counts = {user.id: tracker.project_count(user) for user in users}
    print_users(users, counts)


def command_show_user(args: argparse.Namespace) -> None:
    """Handle show-user."""
    tracker = _tracker(args)
    user = tracker.get_user(args.name)
    projects = tracker.list_projects(user.name)
    tasks = tracker.list_tasks(user_name=user.name)
    print_user_detail(
        user,
        projects,
        tasks,
        _owner_names(tracker),
        _project_titles(tracker),
        _user_names(tracker),
        {project.id: tracker.task_count(project) for project in projects},
    )


def command_edit_user(args: argparse.Namespace) -> None:
    """Handle edit-user."""
    user = _tracker(args).edit_user(args.name, args.new_name, args.email, args.clear_email)
    print_success(f"Updated user {user}")


def command_remove_user(args: argparse.Namespace) -> None:
    """Handle remove-user."""
    user = _tracker(args).remove_user(args.name, cascade=args.cascade)
    print_success(f"Removed user {user}")


def command_add_project(args: argparse.Namespace) -> None:
    """Handle add-project."""
    project = _tracker(args).add_project(args.user, args.title, args.description, args.due_date)
    print_success(f"Added project {project}")


def command_list_projects(args: argparse.Namespace) -> None:
    """Handle list-projects."""
    tracker = _tracker(args)
    projects = tracker.list_projects(args.user)
    message = "No projects found."
    if args.user:
        message = f"No projects found for {args.user}."
    _show_projects(tracker, projects, message)


def command_search_projects(args: argparse.Namespace) -> None:
    """Handle search-projects."""
    tracker = _tracker(args)
    projects = tracker.search_projects(args.query, args.user)
    _show_projects(tracker, projects, f"No projects matched '{args.query}'.")


def command_show_project(args: argparse.Namespace) -> None:
    """Handle show-project."""
    tracker = _tracker(args)
    project = tracker.get_project(args.title)
    tasks = tracker.list_tasks(project_title=project.title)
    print_project_detail(project, tracker.user_name(project.owner_id), tasks, _user_names(tracker))


def command_edit_project(args: argparse.Namespace) -> None:
    """Handle edit-project."""
    project = _tracker(args).edit_project(
        args.title,
        new_title=args.new_title,
        description=args.description,
        due_date=args.due_date,
        clear_due_date=args.clear_due_date,
        owner_name=args.user,
    )
    print_success(f"Updated project {project}")


def command_add_task(args: argparse.Namespace) -> None:
    """Handle add-task."""
    task = _tracker(args).add_task(
        args.project,
        args.title,
        assigned_to=args.assigned_to,
        contributors=split_names(args.contributors),
        status=args.status,
    )
    print_success(f"Added task {task}")


def command_list_tasks(args: argparse.Namespace) -> None:
    """Handle list-tasks."""
    tracker = _tracker(args)
    tasks = tracker.list_tasks(args.project, args.user)
    print_tasks(tasks, _project_titles(tracker), _user_names(tracker))


def command_complete_task(args: argparse.Namespace) -> None:
    """Handle complete-task."""
    _require_task_lookup(args)
    task = _tracker(args).complete_task(args.id, args.project, args.title)
    print_success(f"Completed task {task}")


def command_update_task(args: argparse.Namespace) -> None:
    """Handle update-task."""
    _require_task_lookup(args)
    contributors = None if args.contributors is None else split_names(args.contributors)
    task = _tracker(args).update_task(
        task_id=args.id,
        project_title=args.project,
        task_title=args.title,
        new_title=args.new_title,
        status=args.status,
        assigned_to=args.assigned_to,
        clear_assignee=args.clear_assignee,
        contributors=contributors,
    )
    print_success(f"Updated task {task}")


def command_assign_task(args: argparse.Namespace) -> None:
    """Handle assign-task."""
    task = _tracker(args).assign_task(args.id, args.user, as_contributor=args.as_contributor)
    if args.as_contributor:
        print_success(f"Added contributor on task {task}")
    else:
        print_success(f"Assigned task {task}")


def command_remove_task(args: argparse.Namespace) -> None:
    """Handle remove-task."""
    _require_task_lookup(args)
    task = _tracker(args).remove_task(args.id, args.project, args.title)
    print_success(f"Removed task {task}")


def _common_parser() -> argparse.ArgumentParser:
    """Build a fresh parent parser with the flags shared by every command.

    A new parser is required for each subcommand. Reusing one parent object
    makes argparse reject the second command as a duplicate option.

    Returns:
        A parent parser with --data-dir and --verbose, and without its own help flag.
    """
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--data-dir",
        default=None,
        help="Directory for JSON files (default: ./data or $PROJECT_DATA_DIR)",
    )
    common.add_argument(
        "--verbose",
        action="store_true",
        help="Write debug logs while the command runs",
    )
    return common


def setup_logging(verbose: bool) -> None:
    """Configure process logging.

    Verbose mode prints debug traces. The default level stays quiet so normal
    command output is just the tables and success messages.

    Args:
        verbose: True when the user passed --verbose.
    """
    level = logging.DEBUG if verbose else logging.WARNING
    logging.basicConfig(level=level, format="%(levelname)s %(name)s: %(message)s", force=True)


def main(argv: list[str] | None = None) -> int:
    """Parse arguments and run one tracker command.

    Args:
        argv: Argument list excluding the program name. None reads sys.argv.

    Returns:
        Zero when the command succeeds, one when the tracker reports an error.
    """
    parser = build_parser()
    args = parser.parse_args(argv)
    setup_logging(args.verbose)
    args.data_dir = str(resolve_data_dir(args.data_dir))
    logger.debug("Running command %s with data dir %s", args.command, args.data_dir)
    try:
        args.func(args)
    except ProjectTrackerError as exc:
        logger.debug("Command failed", exc_info=True)
        print_error(str(exc))
        return 1
    except ValueError as exc:
        logger.debug("Invalid input", exc_info=True)
        print_error(str(exc))
        return 1
    return 0


def _tracker(args: argparse.Namespace) -> Tracker:
    """Open a tracker for the data directory already resolved on args.

    Args:
        args: Parsed command arguments.
    """
    return Tracker(args.data_dir)


def _add_task_lookup_arguments(parser: argparse.ArgumentParser) -> None:
    """Add the shared --id or --project/--title lookup flags.

    Args:
        parser: Subcommand parser that identifies one task.
    """
    parser.add_argument("--id", type=int, default=None, help="Task id")
    parser.add_argument("--project", default=None, help="Project title, used with --title")
    parser.add_argument("--title", default=None, help="Task title, used with --project")


def _require_task_lookup(args: argparse.Namespace) -> None:
    """Reject a task command that does not identify a task.

    Args:
        args: Parsed arguments that may include id, project, and title.

    Raises:
        ValueError: Neither an id nor a project-and-title pair was provided.
    """
    if args.id is None and not (args.project and args.title):
        raise ValueError("Pass --id, or both --project and --title")


def _show_projects(tracker: Tracker, projects: list, empty_message: str) -> None:
    """Print a project table using names and task counts from the tracker.

    Args:
        tracker: Open tracker.
        projects: Projects to render.
        empty_message: Message used when the list is empty.
    """
    print_projects(
        projects,
        _owner_names(tracker),
        {project.id: tracker.task_count(project) for project in projects},
        empty_message,
    )


def _user_names(tracker: Tracker) -> dict[int, str]:
    """Map user ids to display names.

    Args:
        tracker: Open tracker.
    """
    return {user.id: user.name for user in tracker.users}


def _owner_names(tracker: Tracker) -> dict[int, str]:
    """Map owner ids to display names.

    Args:
        tracker: Open tracker.
    """
    return _user_names(tracker)


def _project_titles(tracker: Tracker) -> dict[int, str]:
    """Map project ids to titles.

    Args:
        tracker: Open tracker.
    """
    return {project.id: project.title for project in tracker.projects}


if __name__ == "__main__":
    sys.exit(main())
