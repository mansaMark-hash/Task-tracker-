# Architecture and learning notes

## Flow

Command-line arguments → argparse → load_tasks → validation → task operations → output. Read-only operations list or summarize; modifying operations validate then save atomically before reporting success.

The single-file implementation retains the original separation of JSON storage, task logic, formatting and argument parsing.

## JSON schema (unchanged)

```json
[
  {"id": 1, "title": "Study Python", "priority": "high", "due": "2027-01-15", "done": false, "created": "2026-12-25"}
]
```

Valid existing records retain IDs and values, including extra keys. A missing due date is JSON null. IDs are unique positive integers among current records; deleting the highest ID can permit reuse. Pending past-due tasks are overdue, but tasks due today are not. The created date is retained during updates.

## Commands and implementation

| CLI | Operation |
|---|---|
| add | add_task: validate and allocate ID |
| list | visible_tasks and format_task: filter, sort, display |
| done | complete_task |
| reopen | reopen_task |
| update | update_task: validate all requested fields before modifying |
| delete | delete_task |
| stats | task_stats: summarize task states and priorities |

## Reliability and limitations

The original CLI help and eight tests failed. The upgraded version fixes parser, lookup, sorting, formatting and file handling, adds new commands, and validates JSON before writing. Same-directory temporary files and atomic replacement reduce truncation risk. This is a single-writer utility; multiple concurrent writers may lose changes. No database transactions, remote sync, authentication or durable audit history.

## Practice extensions

1. Add a test with a fake task and temporary directory.
2. Add a backwards-compatible category field.
3. Design a durable ID sequence with migration tests.
4. Explore CSV export or SQLite for more complex data.

This upgrade is AI-assisted; describe what you understand and have independently tested when sharing it.
