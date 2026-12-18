"""Unit tests for JSON loading and saving."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from models.project import Project
from models.task import Task
from models.user import User
from utils.errors import StorageError
from utils.storage import JsonStorage


class StorageTests(unittest.TestCase):
    """Missing files, malformed JSON, and round trips use a temporary directory."""

    def setUp(self) -> None:
        """Create an empty directory and reset model counters."""
        self.temporary = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temporary.name)
        User.reset_id_counter()
        Project.reset_id_counter()
        Task.reset_id_counter()

    def tearDown(self) -> None:
        """Remove the temporary directory and reset counters."""
        self.temporary.cleanup()
        User.reset_id_counter()
        Project.reset_id_counter()
        Task.reset_id_counter()

    def test_missing_files_load_as_empty_collections(self) -> None:
        """A new directory has no records and does not raise."""
        storage = JsonStorage(self.data_dir)
        self.assertEqual(storage.load_users(), [])
        self.assertEqual(storage.load_projects(), [])
        self.assertEqual(storage.load_tasks(), [])

    def test_malformed_json_and_non_list_payloads_raise(self) -> None:
        """Broken JSON and a JSON object both become StorageError."""
        users_path = self.data_dir / "users.json"
        users_path.write_text("{", encoding="utf-8")
        storage = JsonStorage(self.data_dir)
        with self.assertRaises(StorageError) as broken:
            storage.load_users()
        self.assertIn("malformed JSON", str(broken.exception))

        users_path.write_text('{"id": 1}\n', encoding="utf-8")
        with self.assertRaises(StorageError) as wrong_shape:
            storage.load_users()
        self.assertIn("JSON list", str(wrong_shape.exception))

    def test_invalid_record_and_duplicate_ids_raise(self) -> None:
        """Records that fail model validation are reported as storage errors."""
        (self.data_dir / "users.json").write_text(
            json.dumps([{"id": 1, "name": "Alex"}, {"id": 1, "name": "Sam"}]),
            encoding="utf-8",
        )
        with self.assertRaises(StorageError) as duplicate:
            JsonStorage(self.data_dir).load_users()
        self.assertIn("Duplicate user id", str(duplicate.exception))

        (self.data_dir / "projects.json").write_text(
            json.dumps([{"id": 1, "title": "CLI Tool"}]),
            encoding="utf-8",
        )
        with self.assertRaises(StorageError) as invalid:
            JsonStorage(self.data_dir).load_projects()
        self.assertIn("invalid project records", str(invalid.exception))

    def test_round_trip_preserves_fields(self) -> None:
        """Saved objects load back with the same ids and relationships."""
        storage = JsonStorage(self.data_dir)
        user = User.create("Alex", "alex@example.com")
        project = Project.create("CLI Tool", user.id, description="Tracker", due_date="2026-12-31")
        task = Task.create(
            "Implement add-task",
            project.id,
            assigned_to=user.id,
            contributor_ids=[user.id],
        )
        storage.save_users([user])
        storage.save_projects([project])
        storage.save_tasks([task])
        self.assertFalse((self.data_dir / "users.json.tmp").exists())

        User.reset_id_counter()
        Project.reset_id_counter()
        Task.reset_id_counter()
        reloaded = JsonStorage(self.data_dir)
        loaded_users = reloaded.load_users()
        loaded_projects = reloaded.load_projects()
        loaded_tasks = reloaded.load_tasks()
        self.assertEqual(loaded_users[0].to_dict(), user.to_dict())
        self.assertEqual(loaded_projects[0].to_dict(), project.to_dict())
        self.assertEqual(loaded_tasks[0].to_dict(), task.to_dict())
        self.assertEqual(User._id_counter, user.id + 1)


if __name__ == "__main__":
    unittest.main()
