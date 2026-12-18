"""Terminal rendering for tracker collections."""

from __future__ import annotations

from datetime import date

from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table

from models.project import Project
from models.task import Task
from models.user import User

console = Console(highlight=False)

_STATUS_STYLES = {
    "pending": "yellow",
    "in_progress": "cyan",
    "complete": "green",
}


def format_date(value: date | None) -> str:
    """Format a date for table cells.

    Args:
        value: Date to display, or None.

    Returns:
        A short month-day-year string, or a dash when there is no date.
    """
    if value is None:
        return "-"
    return value.strftime("%b %d, %Y")


def print_success(message: str) -> None:
    """Print a success message.

    Args:
        message: Text that should be shown in green.
    """
    console.print(f"[green]{escape(message)}[/green]")


def print_error(message: str) -> None:
    """Print an error message.

    Args:
        message: Text that explains what failed.
    """
    console.print(f"[red]Error:[/red] {escape(message)}")


def print_users(users: list[User], project_counts: dict[int, int]) -> None:
    """Render users in a table.

    Args:
        users: Users to display.
        project_counts: Mapping of user id to number of owned projects.
    """
    if not users:
        console.print("[yellow]No users found.[/yellow] Add one with: add-user --name \"Alex\"")
        return
    table = Table(title=f"Users ({len(users)})")
    table.add_column("ID", justify="right", style="cyan")
    table.add_column("Name", style="bold")
    table.add_column("Email")
    table.add_column("Projects", justify="right")
    for user in users:
        table.add_row(
            str(user.id),
            escape(user.name),
            escape(user.email or "-"),
            str(project_counts.get(user.id, 0)),
        )
    console.print(table)


def print_projects(
    projects: list[Project],
    owner_names: dict[int, str],
    task_counts: dict[int, int],
    empty_message: str = "No projects found.",
) -> None:
    """Render projects in a table.

    Args:
        projects: Projects to display.
        owner_names: Mapping of user id to display name.
        task_counts: Mapping of project id to number of tasks.
        empty_message: Text shown when projects is empty.
    """
    if not projects:
        console.print(f"[yellow]{escape(empty_message)}[/yellow]")
        return
    table = Table(title=f"Projects ({len(projects)})")
    table.add_column("ID", justify="right", style="cyan")
    table.add_column("Title", style="bold")
    table.add_column("Owner")
    table.add_column("Due")
    table.add_column("Tasks", justify="right")
    for project in projects:
        due = escape(format_date(project.due_date))
        if project.is_overdue:
            due = f"[red]{due}[/red]"
        table.add_row(
            str(project.id),
            escape(project.title),
            escape(owner_names.get(project.owner_id, "-")),
            due,
            str(task_counts.get(project.id, 0)),
        )
    console.print(table)


def print_tasks(
    tasks: list[Task],
    project_titles: dict[int, str],
    user_names: dict[int, str],
    empty_message: str = "No tasks found.",
) -> None:
    """Render tasks in a table.

    Args:
        tasks: Tasks to display.
        project_titles: Mapping of project id to title.
        user_names: Mapping of user id to display name.
        empty_message: Text shown when tasks is empty.
    """
    if not tasks:
        console.print(f"[yellow]{escape(empty_message)}[/yellow]")
        return
    table = Table(title=f"Tasks ({len(tasks)})")
    table.add_column("ID", justify="right", style="cyan")
    table.add_column("Title", style="bold")
    table.add_column("Project")
    table.add_column("Status")
    table.add_column("Assignee")
    table.add_column("Contributors")
    for task in tasks:
        style = _STATUS_STYLES.get(task.status, "white")
        names = [user_names.get(user_id, str(user_id)) for user_id in task.contributor_ids]
        contributor_text = ", ".join(names) if names else "-"
        assignee = user_names.get(task.assigned_to, "-") if task.assigned_to else "-"
        table.add_row(
            str(task.id),
            escape(task.title),
            escape(project_titles.get(task.project_id, "-")),
            f"[{style}]{escape(task.status)}[/{style}]",
            escape(assignee),
            escape(contributor_text),
        )
    console.print(table)


def print_project_detail(
    project: Project,
    owner_name: str,
    tasks: list[Task],
    user_names: dict[int, str],
) -> None:
    """Render one project and the tasks that belong to it.

    Args:
        project: Project to describe.
        owner_name: Display name of the owner.
        tasks: Tasks linked to the project.
        user_names: Mapping of user id to display name.
    """
    due = escape(format_date(project.due_date))
    if project.is_overdue:
        due = f"{due} [red](overdue)[/red]"
    description = escape(project.description) if project.description else "-"
    body = (
        f"[bold]Owner:[/bold] {escape(owner_name)}\n"
        f"[bold]Due:[/bold] {due}\n"
        f"[bold]Description:[/bold] {description}"
    )
    console.print(Panel(body, title=f"#{project.id} {escape(project.title)}", border_style="blue"))
    print_tasks(
        tasks,
        {project.id: project.title},
        user_names,
        empty_message="This project has no tasks yet.",
    )


def print_user_detail(
    user: User,
    projects: list[Project],
    tasks: list[Task],
    owner_names: dict[int, str],
    project_titles: dict[int, str],
    user_names: dict[int, str],
    task_counts: dict[int, int],
) -> None:
    """Render one user, the projects they own, and the tasks they work on.

    Args:
        user: User to describe.
        projects: Projects owned by the user.
        tasks: Tasks where the user is an assignee or contributor.
        owner_names: Mapping of user id to display name.
        project_titles: Mapping of project id to title.
        user_names: Mapping of user id to display name.
        task_counts: Mapping of project id to number of tasks.
    """
    email = escape(user.email) if user.email else "-"
    body = f"[bold]Email:[/bold] {email}\n[bold]Projects owned:[/bold] {len(projects)}"
    console.print(Panel(body, title=f"#{user.id} {escape(user.name)}", border_style="blue"))
    print_projects(projects, owner_names, task_counts, empty_message="This user has no projects yet.")
    print_tasks(tasks, project_titles, user_names, empty_message="This user has no assigned tasks yet.")
