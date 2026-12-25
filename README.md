# Task Tracker

A simple, offline command-line task manager for daily work and study. Organize tasks by priority and deadline, track progress, edit details, and see a summary of pending or overdue work.

Originally created by Mansa Mark following the [roadmap.sh Task Tracker project](https://roadmap.sh/projects/task-tracker). This upgrade is AI-assisted: it fixes the original implementation and extends it as a learning exercise. Review the code and run the tests yourself before presenting the changes as independent work.

## Features

- Add, list, update, complete, reopen and delete tasks.
- Assign high, medium or low priorities and optional YYYY-MM-DD deadlines.
- Sort pending tasks by priority and deadline; highlight overdue tasks.
- Filter by status, priority, overdue state or case-insensitive title search.
- View progress using `stats`.
- Local JSON with atomic replacement, no third-party Python packages or network connection.

## Quick start (Kali Linux)

```bash
git clone -b portfolio-upgrade https://github.com/mansaMark-hash/Task-tracker-.git
cd "Task-tracker-/task tracker"
python3 tracker.py --help
```

Python 3.10+ recommended. A virtual environment is optional; only standard-library modules are used. On Windows, use `python` in place of `python3`.

## Try it with a separate demo file

```bash
python3 tracker.py --data-file /tmp/tracker-demo.json add "Revise network security" --priority high --due 2027-01-15
python3 tracker.py --data-file /tmp/tracker-demo.json list
python3 tracker.py --data-file /tmp/tracker-demo.json update 1 --title "Revise TCP/IP security" --priority medium
python3 tracker.py --data-file /tmp/tracker-demo.json done 1
python3 tracker.py --data-file /tmp/tracker-demo.json list --all
python3 tracker.py --data-file /tmp/tracker-demo.json reopen 1
python3 tracker.py --data-file /tmp/tracker-demo.json stats
```

IDs assume a new task list. Use `list --all` to find the correct ID if the file already contains records. On Windows choose a writable demo path instead of /tmp.

Additional commands: `list --completed`, `list --priority high --overdue`, `list --all --search python`, `update 1 --due 2027-01-20`, `update 1 --clear-due`, `delete 1`. The original `List` spelling is accepted as an alias; `mark-done` is an alias for `done`.

## Data and privacy

By default, tasks are stored in tasks.json beside tracker.py. Valid existing JSON lists retain their schema and need no migration. The default data filename is ignored by Git; never commit personal task files under other names. A custom path must have an existing parent directory. Back up your data before manual edits. Corrupt or invalid JSON produces an error without overwriting the source. Writes use a temporary file and atomic replacement; this is a **single-writer** application, not a synchronized database.

## Tests

From the repository root:

```bash
python3 -m unittest discover -s "task tracker" -v
python3 -m compileall -q "task tracker/tracker.py"
```

22 local tests passed, including storage and end-to-end CLI cases. Tests use temporary data files, not personal data. GitHub Actions runs these checks on the configured Python versions. See [architecture and learning notes](docs/architecture.md) for the schema, commands and limitations.
