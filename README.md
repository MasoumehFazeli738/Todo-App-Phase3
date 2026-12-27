\# Todo App — Phase 3



A small Flask + SQLite task manager, extended in Phase 3 with a controlled

change (task priority) delivered through an Issue → branch → Pull Request →

tag → Release workflow.



\## Features



\- Create, edit, toggle (Pending / Completed) and delete tasks

\- Search by title/description and filter by status

\- Pagination (default 10 per page, max 100)

\- \*\*Task priority: Low / Medium / High (default: Medium)\*\* — added in v1.1.0

\- Priority badge with color coding in the task list

\- CSRF protection on all HTML forms

\- REST JSON API with a consistent envelope: `{success, message, data}`

\- ISO/IEC 25010 based quality documentation (no fabricated metrics)



\## Tech Stack



| Layer    | Technology              |

|----------|-------------------------|

| Backend  | Flask 3.0.2             |

| Forms    | Flask-WTF 1.2.1         |

| Database | SQLite (Werkzeug 3.0.1) |



\## Project Structure



Phase2\_Final/

├── app.py               # Application: routes, API, DB, validation

├── requirements.txt

├── static/css/style.css

├── templates/           # base.html, index.html, edit.html

├── tests/test\_app.py    # pytest suite (70 tests)

└── docs/PHASE3\_CONFIGURATION\_ITEMS.md



\## Setup



python -m venv venv

.\\venv\\Scripts\\Activate.ps1

pip install -r requirements.txt

python app.py



Then open http://127.0.0.1:5000



Environment variables:



| Variable          | Purpose                                   |

|-------------------|-------------------------------------------|

| `FLASK\_SECRET\_KEY`| Secret key for sessions and CSRF          |

| `TESTING`         | Set to `1` to skip the DB init on import  |

| `DATABASE`        | Override the SQLite file path             |



\## Validation Rules



\- Title: 3–100 characters (required)

\- Description: up to 500 characters (optional)

\- Status: `Pending` or `Completed` only

\- Priority: `Low`, `Medium` or `High` only (default `Medium`)

\- Page size: default 10, maximum 100



\## REST API



All responses use `{ "success": bool, "message": str, "data": ... }`.



| Method | Endpoint                  | Description                                   |

|--------|---------------------------|-----------------------------------------------|

| GET    | `/api/tasks`              | List tasks (`?page=\&per\_page=\&search=\&status=`) |

| POST   | `/api/tasks`              | Create task (`title`, `description?`, `priority?`) |

| GET    | `/api/tasks/<id>`         | Get one task                                  |

| PUT    | `/api/tasks/<id>`         | Update task; priority kept if omitted         |

| DELETE | `/api/tasks/<id>`         | Delete task                                   |

| POST   | `/api/tasks/<id>/toggle`  | Toggle status                                 |

| GET    | `/api/tasks/stats`        | Counts by status                              |



Priority rules:



\- `POST /api/tasks` without `priority` → task is created with `Medium`

\- `PUT /api/tasks/<id>` without `priority` → current priority is preserved

\- Any other value → `400` with code `INVALID\_PRIORITY`



Example:



curl.exe -X POST http://127.0.0.1:5000/api/tasks -H "Content-Type: application/json" -d "{\\"title\\":\\"Write report\\",\\"priority\\":\\"High\\"}"



\## Database and Migration



The `tasks` table has a `priority` column

(`TEXT NOT NULL DEFAULT 'Medium'`). Existing databases are migrated on

startup by `init\_db()`:



\- If the `priority` column is missing, it is added with

&#x20; `ALTER TABLE tasks ADD COLUMN priority TEXT NOT NULL DEFAULT 'Medium'`

\- Existing rows receive `Medium`, so old data stays valid

\- The migration is logged as `Migration applied`



The migration runs only when the app is started (not on import), so the

test database is never touched by accident.



\## Testing



python -m pytest tests/ -q



Latest result: \*\*70 passed\*\* (real SQLite database, no mocked data layer).



Test classes: `TestApi` (17), `TestBugFixes` (14), `TestHtmlRoutes` (11),

`TestPaginationSearchFilter` (9), `TestValidation` (8), `TestSecurity` (5),

`TestDatabase` (4), `TestPriority` (2).



\## Version History



| Version | Date       | Changes                                                     |

|---------|------------|-------------------------------------------------------------|

| v1.0.0  | 2026-12-27 | Baseline Phase 2 software + Phase 3 configuration items     |

| v1.1.0  | 2026-12-28 | Task priority (Low/Medium/High), DB migration, 2 new tests  |



Change was requested in Issue #1, implemented on `feature/task-priority`,

reviewed in PR #2 and merged into `main` (`ccf2585`).



\## Team



Single-member team: Masoumeh Fazeli (professor informed).



\## License



Educational project—Software Engineering course.



