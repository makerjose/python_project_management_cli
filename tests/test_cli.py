"""CLI tests that call main with temporary data and capture stdout."""

from __future__ import annotations

import contextlib
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from main import main
from models.project import Project
from models.task import Task
from models.user import User

_ANSI = re.compile(r"\x1b\[[0-9;]*m")


class CliTests(unittest.TestCase):
    """Run the public commands against mock data directories."""

    def setUp(self) -> None:
        """Create a temporary data directory and reset counters."""
        self.temporary = tempfile.TemporaryDirectory()
        self.data_dir = self.temporary.name
        User.reset_id_counter()
        Project.reset_id_counter()
        Task.reset_id_counter()

    def tearDown(self) -> None:
        """Remove the temporary directory and reset counters."""
        self.temporary.cleanup()
        User.reset_id_counter()
        Project.reset_id_counter()
        Task.reset_id_counter()

    def test_help_exits_successfully(self) -> None:
        """The top-level help text lists the sample commands."""
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            with self.assertRaises(SystemExit) as caught:
                main(["--help"])
        self.assertEqual(caught.exception.code, 0)
        help_text = buffer.getvalue()
        self.assertIn("add-user", help_text)
        self.assertIn("add-project", help_text)
        self.assertIn("complete-task", help_text)

    def test_example_workflow_persists_and_prints_names(self) -> None:
        """The lab's sample commands create data and can mark the task complete."""
        outputs = [
            self.invoke("add-user", "--name", "Alex"),
            self.invoke("add-project", "--user", "Alex", "--title", "CLI Tool"),
            self.invoke("add-task", "--project", "CLI Tool", "--title", "Implement add-task"),
            self.invoke("list-projects", "--user", "Alex"),
            self.invoke("search-projects", "--user", "Alex", "--query", "CLI"),
            self.invoke(
                "complete-task",
                "--project",
                "CLI Tool",
                "--title",
                "Implement add-task",
            ),
            self.invoke("list-tasks", "--project", "CLI Tool"),
        ]
        self.assertTrue(all(code == 0 for code, _text in outputs))
        combined = "\n".join(text for _code, text in outputs)
        self.assertIn("Alex", combined)
        self.assertIn("CLI Tool", combined)
        self.assertIn("Implement add-task", combined)
        self.assertIn("complete", combined)
        users = json.loads((Path(self.data_dir) / "users.json").read_text(encoding="utf-8"))
        tasks = json.loads((Path(self.data_dir) / "tasks.json").read_text(encoding="utf-8"))
        self.assertEqual(users[0]["name"], "Alex")
        self.assertIsNone(users[0]["email"])
        self.assertEqual(tasks[0]["status"], "complete")
        self.assertEqual(tasks[0]["project_id"], 1)

    def test_invalid_email_and_missing_user_return_exit_code_one(self) -> None:
        """Validation and lookup failures print an error and do not save bad data."""
        code, text = self.invoke("add-user", "--name", "Alex", "--email", "nope")
        self.assertEqual(code, 1)
        self.assertIn("Invalid email address", text)
        self.assertFalse((Path(self.data_dir) / "users.json").exists())

        code, text = self.invoke("add-project", "--user", "Missing", "--title", "CLI Tool")
        self.assertEqual(code, 1)
        self.assertIn("No user named", text)

    def test_contributors_and_verbose_logging(self) -> None:
        """A task can list several contributors, and --verbose traces the command."""
        self.invoke("add-user", "--name", "Alex", "--email", "alex@example.com")
        self.invoke("add-user", "--name", "Sam", "--email", "sam@example.com")
        self.invoke("add-project", "--user", "Alex", "--title", "CLI Tool", "--due-date", "Dec 31, 2026")
        code, text = self.invoke(
            "add-task",
            "--project",
            "CLI Tool",
            "--title",
            "Implement add-task",
            "--assigned-to",
            "Alex",
            "--contributors",
            "Sam, Alex",
        )
        self.assertEqual(code, 0)
        self.assertIn("Added task", text)
        error_buffer = io.StringIO()
        with contextlib.redirect_stderr(error_buffer):
            code, text = self.invoke("show-project", "--title", "CLI Tool", "--verbose")
        self.assertEqual(code, 0)
        self.assertIn("Sam", text)
        self.assertIn("Dec 31, 2026", text)
        self.assertIn("Running command show-project", error_buffer.getvalue())

    def test_malformed_data_file_is_reported(self) -> None:
        """A broken users file stops the command with a storage error."""
        (Path(self.data_dir) / "users.json").write_text("{", encoding="utf-8")
        code, text = self.invoke("list-users")
        self.assertEqual(code, 1)
        self.assertIn("malformed JSON", text)

    def invoke(self, *args: str) -> tuple[int, str]:
        """Run one CLI command against this test's data directory.

        Args:
            args: Command arguments, without the program name.

        Returns:
            The exit code and the captured stdout with ANSI colors removed.
        """
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = main([*args, "--data-dir", self.data_dir])
        return code, _ANSI.sub("", buffer.getvalue())


if __name__ == "__main__":
    unittest.main()
