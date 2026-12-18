# Project Management CLI

A command-line tracker for a small development team. Administrators can create users, give each user one or more projects, and add tasks to those projects. Data is stored locally as JSON.

## Features

- Create, list, show, edit, and remove users.
- Add projects to a user and list or search the projects assigned to that user.
- Add tasks to a project, assign them, add contributors, and mark them complete.
- Edit project and task fields. Changes are written back to disk immediately.
- Pretty-printed tables via [Rich](https://github.com/Textualize/rich).
- Flexible due dates via [python-dateutil](https://dateutil.readthedocs.io/), displayed as `Dec 31, 2026`.

## Relationships

```
Person
  └── User
        | owns many
        v
      Project
        | has many
        v
       Task  ---- many contributors ---- User
```

- **One-to-many:** a user owns many projects. A project belongs to one user through `owner_id`.
- **One-to-many:** a project has many tasks. A task belongs to one project through `project_id`.
- **Many-to-many:** users and tasks. `assigned_to` is the primary assignee. `contributor_ids` lists every contributing user. One user can appear on many tasks, and one task can list many users. A project's contributors are the users linked through its tasks.

`User` inherits from `Person`. Names, emails, titles, statuses, and due dates are checked with properties and setters. Each model keeps a class-level id counter.

## Setup

Python 3.10 or newer is required.

With pip:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

With pipenv:

```bash
pipenv install
pipenv shell
```

## Run commands

Run these from the project directory. `--data-dir` and `--verbose` go after the command name. When `--data-dir` is omitted, the CLI uses `$PROJECT_DATA_DIR` if it is set, otherwise the `data/` directory.

```bash
python main.py add-user --name "Alex" --email "alex@example.com"
python main.py add-user --name "Sam" --email "sam@example.com"
python main.py add-project --user "Alex" --title "CLI Tool" --description "Project tracker" --due-date "2026-12-31"
python main.py add-task --project "CLI Tool" --title "Implement add-task" --assigned-to "Alex" --contributors "Sam"
python main.py list-projects --user "Alex"
python main.py search-projects --user "Alex" --query "CLI"
python main.py show-project --title "CLI Tool"
python main.py complete-task --project "CLI Tool" --title "Implement add-task"
python main.py list-tasks --project "CLI Tool"
```

`add-user` matches the short lab form as well. Email is optional:

```bash
python main.py add-user --name "Alex"
python main.py add-project --user "Alex" --title "CLI Tool"
python main.py add-task --project "CLI Tool" --title "Implement add-task"
```

Other commands: `list-users`, `show-user`, `edit-user`, `remove-user`, `edit-project`, `update-task`, `assign-task`, and `remove-task`. Use `--help` on the program or on a command for the flags.

```bash
python main.py --help
python main.py edit-project --help
```

### Data files

| File | Contents |
| --- | --- |
| `data/users.json` | `id`, `name`, `email` |
| `data/projects.json` | `id`, `title`, `description`, `due_date`, `owner_id` |
| `data/tasks.json` | `id`, `title`, `status`, `assigned_to`, `project_id`, `contributor_ids` |

Missing files are treated as empty collections. A file that is not valid JSON, or that is not a list, stops the command with an error instead of crashing on a raw traceback. Writes go to a temporary file and then replace the real file.

Task status is `pending`, `in_progress`, or `complete`.

## Tests and debugging

```bash
python -m unittest discover -s tests -v
```

The tests cover model validation, relationships, JSON load and save failures, tracker rules, and the CLI commands. CLI tests call `main()` with a temporary `--data-dir`, so they do not change `data/`.

To trace a command:

```bash
python main.py list-users --verbose
python -m pdb main.py list-users
```

`--verbose` turns on `logging` debug output, including load counts and the command name. Model and tracker methods log creates, updates, and missing relationships.

## Project layout

```
main.py            CLI entry point (argparse)
models/            Person, User, Project, Task
utils/             validation, JSON storage, tracker, Rich display
data/              local JSON storage
tests/             unit tests
requirements.txt   pip dependencies
Pipfile            pipenv dependencies
```

## Known issues

- The JSON files are not locked. Two processes that save at the same time can overwrite each other.
- User names and project titles are unique without regard to case. `Alex` and `alex` cannot both exist. Task titles must be unique inside a single project so `complete-task --title` can find one task.
- There is no login. Anyone who can run the CLI and read the data directory can change the records.
- Email checking uses a practical pattern. It does not implement the full email specification.
- `python-dateutil` parses many date formats. Ambiguous text can be interpreted in a way you did not intend, so prefer ISO dates (`2026-12-31`) when the exact day matters.
- Deleting a user who still owns projects requires `--cascade`. That flag deletes those projects and their tasks.
