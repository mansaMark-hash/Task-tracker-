"""A local command-line task tracker with JSON storage."""

import argparse
import json
import os
import sys
import tempfile
from datetime import date
from pathlib import Path

DATA_FILE = Path(__file__).with_name("tasks.json")
PRIORITY_RANK = {"high": 0, "medium": 1, "low": 2}
UNCHANGED = object()


# 1. Storage: retain the original list-of-dictionaries JSON format.
def validate_date(value):
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("Due date must use YYYY-MM-DD.")
    try:
        parsed = date.fromisoformat(value)
        if parsed.isoformat() != value:
            raise ValueError
    except ValueError:
        raise ValueError("Due date must use YYYY-MM-DD.") from None
    return value


def validate_title(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Title cannot be empty.")
    return value.strip()


def validate_priority(value):
    if value not in PRIORITY_RANK:
        raise ValueError("Priority must be low, medium or high.")
    return value


def validate_tasks(tasks):
    """Reject damaged data instead of silently erasing or migrating it."""
    if not isinstance(tasks, list):
        raise ValueError("Task data must be a list.")
    used_ids = set()
    required = {"id", "title", "priority", "due", "done", "created"}
    for index, task in enumerate(tasks, start=1):
        if not isinstance(task, dict) or not required.issubset(task):
            raise ValueError(f"Task record {index} is missing required fields.")
        if type(task["id"]) is not int or task["id"] < 1 or task["id"] in used_ids:
            raise ValueError(f"Task record {index} has an invalid or duplicate ID.")
        used_ids.add(task["id"])
        if type(task["done"]) is not bool or task["created"] is None:
            raise ValueError(f"Task record {index} has an invalid status or creation date.")
        if not isinstance(task["priority"], str):
            raise ValueError(f"Task record {index} has an invalid priority.")
        validate_title(task["title"])
        validate_priority(task["priority"])
        validate_date(task["due"])
        validate_date(task["created"])


def load_tasks(path=DATA_FILE):
    """Read tasks from JSON; start empty only when the file is absent."""
    path = Path(path)
    try:
        with path.open("r", encoding="utf-8") as stream:
            tasks = json.load(stream)
    except FileNotFoundError:
        return []
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise ValueError("Task file is not valid JSON. Repair it or restore a backup.") from None
    validate_tasks(tasks)
    return tasks


def save_tasks(tasks, path=DATA_FILE):
    """Write a separate temporary file, then atomically replace the data file."""
    validate_tasks(tasks)
    path = Path(path)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent,
            prefix=".tasks-", suffix=".tmp", delete=False,
        ) as stream:
            temporary = Path(stream.name)
            json.dump(tasks, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


# 2. Task logic (pure apart from intentional mutations of the given list).
def next_id(tasks):
    """Use one more than the highest existing ID."""
    return max((task["id"] for task in tasks), default=0) + 1


def add_task(tasks, title, priority="medium", due=None):
    task = {
        "id": next_id(tasks),
        "title": validate_title(title),
        "priority": validate_priority(priority),
        "due": validate_date(due),
        "done": False,
        "created": date.today().isoformat(),
    }
    tasks.append(task)
    return task


def find_task(tasks, task_id):
    for task in tasks:
        if task["id"] == task_id:
            return task
    raise ValueError(f"No task with id {task_id}.")


def complete_task(tasks, task_id):
    task = find_task(tasks, task_id)
    task["done"] = True
    return task


def reopen_task(tasks, task_id):
    task = find_task(tasks, task_id)
    task["done"] = False
    return task


def delete_task(tasks, task_id):
    task = find_task(tasks, task_id)
    tasks.remove(task)
    return task


def update_task(tasks, task_id, *, title=UNCHANGED, priority=UNCHANGED, due=UNCHANGED):
    """Apply changes only after every supplied field passes validation."""
    task = find_task(tasks, task_id)
    changes = {}
    if title is not UNCHANGED:
        changes["title"] = validate_title(title)
    if priority is not UNCHANGED:
        changes["priority"] = validate_priority(priority)
    if due is not UNCHANGED:
        changes["due"] = validate_date(due)
    if not changes:
        raise ValueError("Provide at least one change.")
    task.update(changes)
    return task


def is_overdue(task, today):
    return not task["done"] and task["due"] is not None and task["due"] < today


def visible_tasks(tasks, show_all=False, *, completed=False, priority=None,
                  overdue=False, search=None, today=None):
    """Default to pending tasks, ordered by priority then due date."""
    today = today or date.today().isoformat()
    if completed and overdue:
        raise ValueError("Completed tasks cannot be overdue.")
    chosen = [
        task for task in tasks
        if (show_all or task["done"] == completed)
        and (priority is None or task["priority"] == priority)
        and (not overdue or is_overdue(task, today))
        and (search is None or search.casefold() in task["title"].casefold())
    ]
    return sorted(chosen, key=lambda task: (
        task["done"], PRIORITY_RANK[task["priority"]],
        task["due"] is None, task["due"] or "", task["id"],
    ))


def task_stats(tasks, today=None):
    today = today or date.today().isoformat()
    pending = [task for task in tasks if not task["done"]]
    return {
        "total": len(tasks),
        "pending": len(pending),
        "completed": len(tasks) - len(pending),
        "overdue": sum(is_overdue(task, today) for task in pending),
        "pending_by_priority": {
            priority: sum(task["priority"] == priority for task in pending)
            for priority in PRIORITY_RANK
        },
    }


# 3. Display: return one line for all tasks, including those without deadlines.
def format_task(task, today=None):
    today = today or date.today().isoformat()
    box = "[x]" if task["done"] else "[ ]"
    line = f'{box} {task["id"]:>3} {task["priority"].upper():<6} {task["title"]}'
    if task["due"]:
        line += f' (due {task["due"]})'
    if is_overdue(task, today):
        line += " OVERDUE"
    return line


# 4. CLI: preserve the original commands, and add useful everyday operations.
def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-file", type=Path, default=DATA_FILE,
                        help="JSON path (default: tasks.json next to tracker.py)")
    sub = parser.add_subparsers(dest="command", required=True)

    add = sub.add_parser("add", help="add a task")
    add.add_argument("title")
    add.add_argument("--priority", choices=list(PRIORITY_RANK), default="medium")
    add.add_argument("--due", help="due date as YYYY-MM-DD")

    listing = sub.add_parser("list", aliases=["List"], help="show tasks")
    status = listing.add_mutually_exclusive_group()
    status.add_argument("--all", action="store_true", help="include completed tasks")
    status.add_argument("--completed", action="store_true", help="show only completed tasks")
    listing.add_argument("--priority", choices=list(PRIORITY_RANK))
    listing.add_argument("--overdue", action="store_true", help="show past-due pending tasks")
    listing.add_argument("--search", help="case-insensitive title search")

    for command, aliases, help_text in (
        ("done", ["mark-done"], "complete a task"),
        ("reopen", [], "return a task to pending"),
        ("delete", [], "remove a task"),
    ):
        operation = sub.add_parser(command, aliases=aliases, help=help_text)
        operation.add_argument("id", type=int)

    update = sub.add_parser("update", help="edit a task")
    update.add_argument("id", type=int)
    update.add_argument("--title")
    update.add_argument("--priority", choices=list(PRIORITY_RANK))
    deadline = update.add_mutually_exclusive_group()
    deadline.add_argument("--due", help="new due date as YYYY-MM-DD")
    deadline.add_argument("--clear-due", action="store_true", help="remove due date")

    sub.add_parser("stats", help="summarize task status and priority")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        tasks = load_tasks(args.data_file)
        command = args.command.lower()
        if command == "list":
            chosen = visible_tasks(tasks, args.all, completed=args.completed,
                                   priority=args.priority, overdue=args.overdue,
                                   search=args.search)
            for task in chosen:
                print(format_task(task))
            if not chosen:
                print("No matching tasks.")
            return 0
        if command == "stats":
            stats = task_stats(tasks)
            print(f'Total: {stats["total"]}')
            print(f'Pending: {stats["pending"]}')
            print(f'Completed: {stats["completed"]}')
            print(f'Overdue: {stats["overdue"]}')
            for priority, count in stats["pending_by_priority"].items():
                print(f"Pending {priority}: {count}")
            return 0

        if command == "add":
            task = add_task(tasks, args.title, args.priority, args.due)
            action = "Added"
        elif command in ("done", "mark-done"):
            task = complete_task(tasks, args.id)
            action = "Completed"
        elif command == "reopen":
            task = reopen_task(tasks, args.id)
            action = "Reopened"
        elif command == "delete":
            task = delete_task(tasks, args.id)
            action = "Deleted"
        elif command == "update":
            task = update_task(
                tasks, args.id,
                title=args.title if args.title is not None else UNCHANGED,
                priority=args.priority if args.priority is not None else UNCHANGED,
                due=None if args.clear_due else (
                    args.due if args.due is not None else UNCHANGED
                ),
            )
            action = "Updated"
        save_tasks(tasks, args.data_file)
        print(f'{action}: #{task["id"]} {task["title"]}')
        return 0
    except ValueError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"Error accessing task data: {error.strerror or 'file operation failed'}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
