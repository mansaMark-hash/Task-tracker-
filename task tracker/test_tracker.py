import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import tracker


SCRIPT = Path(__file__).with_name("tracker.py").resolve()


class TestTracker(unittest.TestCase):
    def test_add_assigns_ids(self):
        tasks = []
        first = tracker.add_task(tasks, "A")
        second = tracker.add_task(tasks, "B")
        self.assertEqual((first["id"], second["id"]), (1, 2))

    def test_id_does_not_collide_after_delete(self):
        tasks = []
        tracker.add_task(tasks, "A")
        tracker.add_task(tasks, "B")
        tracker.delete_task(tasks, 1)
        self.assertEqual(tracker.add_task(tasks, "C")["id"], 3)

    def test_empty_title_rejected(self):
        with self.assertRaises(ValueError):
            tracker.add_task([], " ")

    def test_invalid_priority_and_date_rejected(self):
        for options in [{"priority": "urgent"}, {"due": "20-10-2026"},
                        {"due": "2026-02-30"}, {"due": "20261020"}]:
            with self.subTest(options=options), self.assertRaises(ValueError):
                tracker.add_task([], "x", **options)

    def test_complete_hide_and_reopen(self):
        tasks = []
        tracker.add_task(tasks, "A")
        tracker.complete_task(tasks, 1)
        self.assertEqual(tracker.visible_tasks(tasks), [])
        self.assertEqual(len(tracker.visible_tasks(tasks, show_all=True)), 1)
        self.assertEqual(len(tracker.visible_tasks(tasks, completed=True)), 1)
        tracker.reopen_task(tasks, 1)
        self.assertEqual(len(tracker.visible_tasks(tasks)), 1)

    def test_find_later_id(self):
        tasks = [tracker.add_task([], "first"), {
            "id": 2, "title": "second", "done": False}]
        self.assertEqual(tracker.find_task(tasks, 2)["title"], "second")

    def test_missing_id(self):
        tasks = []
        tracker.add_task(tasks, "A")
        with self.assertRaises(ValueError):
            tracker.complete_task(tasks, 99)

    def test_sorting_priority_then_due(self):
        tasks = []
        tracker.add_task(tasks, "low", "low")
        tracker.add_task(tasks, "high late", "high", "2026-12-01")
        tracker.add_task(tasks, "high soon", "high", "2026-11-01")
        tracker.add_task(tasks, "high no deadline", "high")
        order = [task["title"] for task in tracker.visible_tasks(tasks)]
        self.assertEqual(order, ["high soon", "high late", "high no deadline", "low"])

    def test_duplicate_due_display_and_overdue_flag(self):
        tasks = []
        task = tracker.add_task(tasks, "old", due="2020-01-01")
        result = tracker.format_task(task, today="2026-10-14")
        self.assertEqual(result.count("due"), 1)
        self.assertIn("OVERDUE", result)
        tracker.complete_task(tasks, task["id"])
        self.assertNotIn("OVERDUE", tracker.format_task(task, today="2026-10-14"))

    def test_no_due_and_today_format(self):
        tasks = []
        self.assertIn("example", tracker.format_task(tracker.add_task(tasks, "example")))
        self.assertNotIn("OVERDUE", tracker.format_task(
            tracker.add_task(tasks, "today", due="2026-10-14"), "2026-10-14"))

    def test_update_and_clear_due(self):
        tasks = []
        original = tracker.add_task(tasks, "old", due="2026-12-31")
        created = original["created"]
        tracker.update_task(tasks, original["id"], title="new", priority="high", due=None)
        self.assertEqual(original["title"], "new")
        self.assertEqual(original["priority"], "high")
        self.assertIsNone(original["due"])
        self.assertEqual(original["created"], created)
        self.assertEqual(original["id"], 1)

    def test_bad_update_is_atomic(self):
        tasks = []
        task = tracker.add_task(tasks, "original")
        with self.assertRaises(ValueError):
            tracker.update_task(tasks, task["id"], title="edited", due="nonsense")
        self.assertEqual(task["title"], "original")

    def test_update_without_fields_rejected(self):
        tasks = []
        tracker.add_task(tasks, "A")
        with self.assertRaises(ValueError):
            tracker.update_task(tasks, 1)

    def test_filters_and_stats(self):
        tasks = []
        tracker.add_task(tasks, "Report", "high", "2025-01-01")
        tracker.add_task(tasks, "Email", "low", "2027-01-01")
        tracker.add_task(tasks, "Finished", "medium", "2025-01-01")
        tracker.complete_task(tasks, 3)
        chosen = tracker.visible_tasks(tasks, priority="high", overdue=True,
                                       search="REPORT", today="2026-01-01")
        self.assertEqual([task["id"] for task in chosen], [1])
        stats = tracker.task_stats(tasks, today="2026-01-01")
        self.assertEqual(stats, {"total": 3, "pending": 2, "completed": 1,
                                 "overdue": 1, "pending_by_priority": {
                                     "high": 1, "medium": 0, "low": 1}})


class TestStorage(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "tasks.json"

    def tearDown(self):
        self.temp.cleanup()

    def test_missing_file(self):
        self.assertEqual(tracker.load_tasks(self.path), [])

    def test_roundtrip_and_original_schema(self):
        tasks = []
        task = tracker.add_task(tasks, "Read résumé")
        task["extra_field"] = "preserved"
        tracker.save_tasks(tasks, self.path)
        self.assertEqual(tracker.load_tasks(self.path), tasks)
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8")), tasks)
        self.assertEqual(list(self.path.parent.glob("*.tmp")), [])

    def test_invalid_json_and_schema_rejected(self):
        cases = ["{", "{}", "[null]", '[{"id": 1}]']
        for payload in cases:
            self.path.write_text(payload)
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                tracker.load_tasks(self.path)

    def test_duplicate_ids_rejected(self):
        tasks = []
        task = tracker.add_task(tasks, "a")
        self.path.write_text(json.dumps([task, task]))
        with self.assertRaises(ValueError):
            tracker.load_tasks(self.path)

    def test_failed_replace_keeps_original_data(self):
        tasks = []
        tracker.add_task(tasks, "first")
        tracker.save_tasks(tasks, self.path)
        before = self.path.read_bytes()
        tracker.add_task(tasks, "second")
        with patch.object(Path, "replace", side_effect=OSError("synthetic failure")):
            with self.assertRaises(OSError):
                tracker.save_tasks(tasks, self.path)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.path.parent.glob("*.tmp")), [])


class TestCLI(unittest.TestCase):
    setUp = TestStorage.setUp
    tearDown = TestStorage.tearDown

    def call(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--data-file", str(self.path), *args],
            capture_output=True, text=True,
        )

    def test_end_to_end(self):
        self.assertEqual(self.call("add", "Study Python", "--priority", "high", "--due", "2020-01-01").returncode, 0)
        self.assertEqual(self.call("add", "Exercise").returncode, 0)
        result = self.call("list", "--priority", "high", "--overdue")
        self.assertEqual(result.returncode, 0)
        self.assertIn("Study Python", result.stdout)
        self.assertIn("OVERDUE", result.stdout)
        self.assertNotIn("Exercise", result.stdout)
        self.assertEqual(self.call("done", "1").returncode, 0)
        self.assertNotIn("Study Python", self.call("list").stdout)
        self.assertIn("Study Python", self.call("List", "--all").stdout)
        self.assertIn("Study Python", self.call("list", "--completed").stdout)
        self.assertEqual(self.call("reopen", "1").returncode, 0)
        self.assertEqual(self.call("update", "1", "--title", "Study Flask", "--clear-due").returncode, 0)
        self.assertIn("Study Flask", self.call("list", "--search", "FLASK").stdout)
        self.assertNotIn("due", self.call("list", "--search", "FLASK").stdout)
        self.assertIn("Pending: 2", self.call("stats").stdout)
        self.assertEqual(self.call("delete", "2").returncode, 0)
        self.assertEqual(len(tracker.load_tasks(self.path)), 1)

    def test_corrupted_file_preserved(self):
        original = b"broken-json"
        self.path.write_bytes(original)
        result = self.call("add", "Do not overwrite")
        self.assertEqual(result.returncode, 1)
        self.assertIn("not valid JSON", result.stderr)
        self.assertEqual(self.path.read_bytes(), original)

    def test_invalid_arguments_do_not_create_data(self):
        self.assertEqual(self.call("add", "invalid", "--due", "tomorrow").returncode, 1)
        self.assertFalse(self.path.exists())
        self.assertNotEqual(self.call("update", "1").returncode, 0)
        self.assertFalse(self.path.exists())


if __name__ == "__main__":
    unittest.main()
