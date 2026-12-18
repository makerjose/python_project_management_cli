"""Unit tests for tracker rules and persistence across instances."""

from __future__ import annotations

import logging
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from models.project import Project
from models.task import Task
from models.user import User
from utils.errors import DuplicateError, NotFoundError, ProjectTrackerError, StorageError
from utils.tracker import Tracker


class TrackerTests(unittest.TestCase):
    """Exercise create, search, edit, complete, and delete behavior."""

    def setUp(self) -> None:
        """Give each test a private data directory and fresh counters."""
        self.temporary = tempfile.TemporaryDirectory()
        self.data_dir = self.temporary.name
        User.reset_id_counter()
        Project.reset_id_counter()
        Task.reset_id_counter()

    def tearDown(self) -> None:
        """Remove temporary files and reset counters."""
        self.temporary.cleanup()
        User.reset_id_counter()
        Project.reset_id_counter()
        Task.reset_id_counter()

    def test_add_list_and_reject_duplicates(self) -> None:
        """Users and projects can be added once, then found by name."""
        tracker = Tracker(self.data_dir)
        alex = tracker.add_user("Alex", "alex@example.com")
        tracker.add_project("alex", "CLI Tool", "A tracker", "2026-12-31")
        self.assertEqual(tracker.list_users()[0].id, alex.id)
        self.assertEqual(tracker.project_count(alex), 1)
        owned = tracker.list_projects("Alex")
        self.assertEqual(owned[0].title, "CLI Tool")
        self.assertEqual(owned[0].due_date, date(2026, 12, 31))
        with self.assertRaises(DuplicateError):
            tracker.add_user("ALEX", "other@example.com")
        with self.assertRaises(DuplicateError):
            tracker.add_user("Sam", "alex@example.com")
        with self.assertRaises(DuplicateError):
            tracker.add_project("Alex", "cli tool")
        with self.assertRaises(NotFoundError):
            tracker.add_project("Missing", "Website")

    def test_search_is_limited_to_the_requested_user(self) -> None:
        """Search matches title or description and can stay inside one user's projects."""
        tracker = Tracker(self.data_dir)
        tracker.add_user("Alex")
        tracker.add_user("Sam")
        tracker.add_project("Alex", "CLI Tool", "Command line tracker")
        tracker.add_project("Sam", "Website", "Marketing site with a CLI mention")
        alex_matches = tracker.search_projects("cli", "Alex")
        self.assertEqual([project.title for project in alex_matches], ["CLI Tool"])
        all_matches = tracker.search_projects("cli")
        self.assertEqual([project.title for project in all_matches], ["CLI Tool", "Website"])
        with self.assertRaises(ValueError):
            tracker.search_projects("   ")

    def test_tasks_can_be_assigned_completed_and_reloaded(self) -> None:
        """Task edits survive a new Tracker opened on the same directory."""
        tracker = Tracker(self.data_dir)
        tracker.add_user("Alex", "alex@example.com")
        tracker.add_user("Sam", "sam@example.com")
        tracker.add_project("Alex", "CLI Tool", due_date="January 5, 2027")
        task = tracker.add_task(
            "CLI Tool",
            "Implement add-task",
            assigned_to="Alex",
            contributors=["Sam"],
        )
        self.assertEqual(task.assigned_to, 1)
        self.assertEqual(task.contributor_ids, (2,))
        tracker.assign_task(task.id, "Alex", as_contributor=True)
        tracker.complete_task(project_title="CLI Tool", task_title="Implement add-task")

        User.reset_id_counter()
        Project.reset_id_counter()
        Task.reset_id_counter()
        reloaded = Tracker(self.data_dir)
        stored = reloaded.get_task(task.id)
        self.assertEqual(stored.status, "complete")
        self.assertEqual(stored.contributor_ids, (2, 1))
        self.assertEqual(reloaded.list_tasks(user_name="Sam"), [stored])
        self.assertEqual(reloaded.projects[0].due_date, date(2027, 1, 5))
        next_user = reloaded.add_user("Jamie")
        self.assertEqual(next_user.id, 3)

    def test_edit_project_and_block_user_delete_until_cascade(self) -> None:
        """Project edits persist, and owned projects stop a user from being deleted."""
        tracker = Tracker(self.data_dir)
        tracker.add_user("Alex")
        tracker.add_user("Sam")
        tracker.add_project("Alex", "CLI Tool", "Draft")
        tracker.add_task("CLI Tool", "Write parser", assigned_to="Sam")
        updated = tracker.edit_project(
            "CLI Tool",
            new_title="CLI Tool v2",
            description="Revised",
            due_date="2026-02-01",
            owner_name="Sam",
        )
        self.assertEqual(updated.title, "CLI Tool v2")
        self.assertEqual(updated.owner_id, 2)
        with self.assertRaises(ProjectTrackerError):
            tracker.remove_user("Sam")
        tracker.remove_user("Sam", cascade=True)
        self.assertEqual(tracker.list_projects(), [])
        self.assertEqual(tracker.list_tasks(), [])
        self.assertEqual([user.name for user in tracker.list_users()], ["Alex"])

    def test_duplicate_titles_in_loaded_files_are_rejected(self) -> None:
        """Inconsistent JSON is reported when the tracker starts."""
        tracker = Tracker(self.data_dir)
        tracker.add_user("Alex")
        users_path = Path(self.data_dir) / "users.json"
        users_path.write_text(
            '[{"id": 1, "name": "Alex", "email": null},'
            ' {"id": 2, "name": "alex", "email": null}]\n',
            encoding="utf-8",
        )
        User.reset_id_counter()
        with self.assertRaises(StorageError):
            Tracker(self.data_dir)

    def test_mutations_are_logged(self) -> None:
        """Adding a user writes an info log for debugging."""
        tracker = Tracker(self.data_dir)
        with self.assertLogs("project_cli", level="INFO") as captured:
            tracker.add_user("Alex")
        self.assertTrue(any("Added user" in message and "Alex" in message for message in captured.output))
        self.assertEqual(logging.getLogger("project_cli").name, "project_cli")


if __name__ == "__main__":
    unittest.main()
