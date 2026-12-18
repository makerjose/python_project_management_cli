"""Unit tests for Person, User, Project, and Task."""

from __future__ import annotations

import sys
import unittest
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from models.person import Person
from models.project import Project
from models.task import Task
from models.user import User


class ModelTests(unittest.TestCase):
    """Cover validation, inheritance, counters, and relationships."""

    def setUp(self) -> None:
        """Start each test with fresh id counters."""
        User.reset_id_counter()
        Project.reset_id_counter()
        Task.reset_id_counter()

    def tearDown(self) -> None:
        """Leave counters clean for any later test module."""
        User.reset_id_counter()
        Project.reset_id_counter()
        Task.reset_id_counter()

    def test_user_inherits_person_and_validates_email(self) -> None:
        """User is a Person and rejects a malformed email through the setter."""
        user = User.create("Alex", "alex@example.com")
        self.assertIsInstance(user, Person)
        self.assertEqual(user.email, "alex@example.com")
        user.email = "new@example.com"
        self.assertEqual(str(user), "Alex <new@example.com> (id 1)")
        with self.assertRaises(ValueError):
            user.email = "not-an-email"

    def test_name_is_required_and_whitespace_is_collapsed(self) -> None:
        """Blank names fail and extra spaces are stored as a single space."""
        user = User("  Alex   Kim  ")
        self.assertEqual(user.name, "Alex Kim")
        with self.assertRaises(ValueError):
            user.name = "   "

    def test_id_counter_and_collection_round_trip(self) -> None:
        """Class methods allocate ids and rebuild a collection from dicts."""
        first = User.create("Alex")
        second = User.create("Sam", "sam@example.com")
        self.assertEqual(first.id, 1)
        self.assertEqual(second.id, 2)
        self.assertEqual(User._id_counter, 3)
        payload = [first.to_dict(), second.to_dict()]
        User.reset_id_counter()
        loaded = User.collection_from_dicts(payload)
        User.sync_id_counter(loaded)
        self.assertEqual([user.name for user in loaded], ["Alex", "Sam"])
        self.assertEqual(User._id_counter, 3)
        self.assertIn("name=", repr(loaded[0]))

    def test_user_project_relationship(self) -> None:
        """A user lists only the projects they own."""
        alex = User.create("Alex")
        sam = User.create("Sam")
        first = Project.create("CLI Tool", alex.id, description="Tracker")
        second = Project.create("Website", sam.id)
        self.assertEqual(alex.owned_projects([first, second]), [first])
        self.assertEqual(sam.owned_projects([first, second]), [second])

    def test_due_date_parses_written_dates_and_rejects_garbage(self) -> None:
        """python-dateutil accepts a written date and the setter rejects junk."""
        project = Project.create("CLI Tool", 1, due_date="Dec 31, 2026")
        self.assertEqual(project.due_date, date(2026, 12, 31))
        project.due_date = datetime(2027, 1, 5, 15, 30)
        self.assertEqual(project.due_date, date(2027, 1, 5))
        project.due_date = ""
        self.assertIsNone(project.due_date)
        self.assertFalse(project.is_overdue)
        project.due_date = "2000-01-01"
        self.assertTrue(project.is_overdue)
        with self.assertRaises(ValueError):
            project.due_date = "definitely-not-a-date"
        with self.assertRaises(ValueError):
            Project.create("   ", 1)

    def test_task_status_completion_and_many_to_many_contributors(self) -> None:
        """Tasks normalize status and keep a contributor list shared with users."""
        alex = User.create("Alex")
        sam = User.create("Sam")
        project = Project.create("CLI Tool", alex.id)
        task = Task.create(
            "Implement add-task",
            project.id,
            assigned_to=alex.id,
            contributor_ids=[sam.id],
        )
        self.assertEqual(task.status, "pending")
        task.status = "done"
        self.assertEqual(task.status, "complete")
        task.status = "pending"
        task.complete()
        self.assertEqual(task.status, "complete")
        task.add_contributor(alex.id)
        task.add_contributor(alex.id)
        self.assertEqual(task.contributor_ids, (sam.id, alex.id))
        self.assertEqual(task.contributors([alex, sam]), [sam, alex])
        self.assertIn(task, alex.contributed_tasks([task]))
        self.assertIn(task, sam.contributed_tasks([task]))
        self.assertEqual(project.tasks_for([task]), [task])
        self.assertEqual(project.contributor_ids([task]), [alex.id, sam.id])
        with self.assertRaises(ValueError):
            task.status = "archived"
        restored = Task.collection_from_dicts([task.to_dict()])
        self.assertEqual(restored[0].status, "complete")
        self.assertEqual(str(restored[0]), f"Implement add-task [complete] (id {task.id})")


if __name__ == "__main__":
    unittest.main()
