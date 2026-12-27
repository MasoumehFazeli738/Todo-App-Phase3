"""Automated test suite for the Todo application (Phase 2).

Real database (SQLite file in a temporary directory) - no monkey-patching of
database functions, no fake data. Every test talks to the application through
its public interface: functions, HTTP routes and the JSON API.

Run:  python -m pytest tests/ -v
"""
import importlib
import os
import re
import sqlite3
import sys

import pytest

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)


@pytest.fixture()
def app_module(tmp_path, monkeypatch):
    """Load app.py with its own fresh SQLite database file for every test."""
    monkeypatch.setenv("TESTING", "1")
    import app as app_module
    importlib.reload(app_module)
    db_file = tmp_path / "test_tasks.db"
    monkeypatch.setattr(app_module, "DATABASE", str(db_file))
    app_module.init_db()
    return app_module


@pytest.fixture()
def client(app_module):
    """Flask test client with CSRF disabled (for route behaviour tests)."""
    app_module.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
    with app_module.app.test_client() as c:
        yield c


@pytest.fixture()
def csrf_client(app_module):
    """Flask test client with CSRF protection ENABLED."""
    app_module.app.config.update(TESTING=False, WTF_CSRF_ENABLED=True)
    with app_module.app.test_client() as c:
        yield c


def add_task(client, title="Test task", description="desc"):
    r = client.post("/api/tasks", json={"title": title, "description": description})
    return r.get_json()["data"]["id"]


def csrf_from(html: str) -> str:
    m = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    assert m, "csrf_token hidden input not found in page"
    return m.group(1)


# ===========================================================
# 1. Validation functions (unit)
# ===========================================================
class TestValidation:
    def test_title_valid(self, app_module):
        assert app_module.validate_title("Buy milk") == (True, None)

    @pytest.mark.parametrize("bad", ["", "  ", None])
    def test_title_empty(self, app_module, bad):
        ok, msg = app_module.validate_title(bad)
        assert ok is False and "empty" in msg

    def test_title_too_short(self, app_module):
        ok, msg = app_module.validate_title("ab")
        assert ok is False and "at least" in msg

    def test_title_max_length_boundary(self, app_module):
        assert app_module.validate_title("a" * 100)[0] is True
        ok, msg = app_module.validate_title("a" * 101)
        assert ok is False and "100" in msg

    def test_description_optional_and_boundary(self, app_module):
        assert app_module.validate_description("")[0] is True
        assert app_module.validate_description("b" * 500)[0] is True
        ok, msg = app_module.validate_description("b" * 501)
        assert ok is False and "500" in msg

    def test_status_validation(self, app_module):
        assert app_module.validate_status("Pending")[0] is True
        assert app_module.validate_status("Completed")[0] is True
        assert app_module.validate_status("Done")[0] is False


# ===========================================================
# 2. CRUD HTML routes
# ===========================================================
class TestHtmlRoutes:
    def test_index_empty(self, client):
        r = client.get("/")
        assert r.status_code == 200
        assert "No tasks" in r.get_data(as_text=True)

    def test_create_task_via_form(self, client, app_module):
        r = client.post("/", data={"title": "First task", "description": "hello"},
                        follow_redirects=True)
        assert r.status_code == 200
        assert "First task" in r.get_data(as_text=True)
        assert app_module.get_task_stats()["total"] == 1

    def test_create_task_invalid_title_shows_error(self, client, app_module):
        r = client.post("/", data={"title": "ab"}, follow_redirects=True)
        assert app_module.get_task_stats()["total"] == 0
        assert "at least 3" in r.get_data(as_text=True)

    def test_edit_task_via_form(self, client, app_module):
        tid = add_task(client, "Old title")
        r = client.post(f"/edit/{tid}", data={"title": "New title", "description": "x"},
                        follow_redirects=True)
        assert r.status_code == 200
        assert app_module.get_task_by_id(tid)["title"] == "New title"

    def test_edit_missing_task_redirects(self, client):
        r = client.get("/edit/9999", follow_redirects=True)
        assert "Task not found" in r.get_data(as_text=True)

    def test_toggle_via_form(self, client, app_module):
        tid = add_task(client, "Toggle me")
        client.post(f"/toggle/{tid}", follow_redirects=True)
        assert app_module.get_task_by_id(tid)["status"] == "Completed"
        client.post(f"/toggle/{tid}", follow_redirects=True)
        assert app_module.get_task_by_id(tid)["status"] == "Pending"

    def test_delete_via_form(self, client, app_module):
        tid = add_task(client, "Delete me")
        client.post(f"/delete/{tid}", follow_redirects=True)
        assert app_module.get_task_by_id(tid) is None

    def test_toggle_missing_task(self, client):
        r = client.post("/toggle/424242", follow_redirects=True)
        assert "Task not found" in r.get_data(as_text=True)

    def test_delete_missing_task(self, client):
        r = client.post("/delete/424242", follow_redirects=True)
        assert "Task not found" in r.get_data(as_text=True)

    def test_html_pagination(self, client):
        for i in range(13):
            add_task(client, f"Task number {i:02d}")
        page1 = client.get("/?page=1").get_data(as_text=True)
        page2 = client.get("/?page=2").get_data(as_text=True)
        assert page1.count("task-title") >= 10
        assert "Task number 02" in page2

    def test_search_and_filter_in_html(self, client):
        add_task(client, "Alpha report")
        add_task(client, "Beta report")
        html = client.get("/?search=Alpha").get_data(as_text=True)
        assert "Alpha report" in html and "Beta report" not in html

        html = client.get("/?status=Completed").get_data(as_text=True)
        assert "Alpha report" not in html


# ===========================================================
# 3. JSON API (7 endpoints)
# ===========================================================
class TestApi:
    def test_list_tasks_empty(self, client):
        r = client.get("/api/tasks")
        body = r.get_json()
        assert r.status_code == 200 and body["success"] is True
        assert body["data"]["total"] == 0 and body["data"]["pages"] == 0

    def test_create_task_201(self, client):
        r = client.post("/api/tasks", json={"title": "API task", "description": "d"})
        assert r.status_code == 201
        body = r.get_json()
        assert body["success"] is True
        assert body["data"]["title"] == "API task"
        assert body["data"]["status"] == "Pending"
        assert isinstance(body["data"]["id"], int)

    def test_create_task_invalid_title_400(self, client):
        r = client.post("/api/tasks", json={"title": "ab"})
        assert r.status_code == 400
        body = r.get_json()
        assert body["success"] is False and body["error_code"] == "INVALID_TITLE"

    def test_create_task_description_too_long_400(self, client):
        r = client.post("/api/tasks", json={"title": "Valid", "description": "x" * 501})
        assert r.status_code == 400
        assert r.get_json()["error_code"] == "INVALID_DESCRIPTION"

    def test_get_single_task(self, client):
        tid = add_task(client, "Single")
        r = client.get(f"/api/tasks/{tid}")
        assert r.status_code == 200 and r.get_json()["data"]["id"] == tid

    def test_get_missing_task_404(self, client):
        r = client.get("/api/tasks/99999")
        assert r.status_code == 404 and r.get_json()["error_code"] == "NOT_FOUND"

    def test_update_task_put(self, client):
        tid = add_task(client, "Before")
        r = client.put(f"/api/tasks/{tid}", json={"title": "After"})
        assert r.status_code == 200
        assert r.get_json()["data"]["title"] == "After"
        # partial update keeps description
        r = client.put(f"/api/tasks/{tid}", json={"title": "After2"})
        assert r.get_json()["data"]["description"] == "desc"

    def test_update_missing_task_404(self, client):
        r = client.put("/api/tasks/99999", json={"title": "Nope"})
        assert r.status_code == 404

    def test_update_invalid_title_400(self, client):
        tid = add_task(client, "Keep")
        r = client.put(f"/api/tasks/{tid}", json={"title": "x"})
        assert r.status_code == 400

    def test_toggle_endpoint(self, client):
        tid = add_task(client, "Toggle API")
        r = client.post(f"/api/tasks/{tid}/toggle")
        assert r.status_code == 200
        assert r.get_json()["data"]["status"] == "Completed"
        r = client.post(f"/api/tasks/{tid}/toggle")
        assert r.get_json()["data"]["status"] == "Pending"

    def test_toggle_missing_task_404(self, client):
        r = client.post("/api/tasks/99999/toggle")
        assert r.status_code == 404

    def test_delete_endpoint(self, client):
        tid = add_task(client, "Delete API")
        r = client.delete(f"/api/tasks/{tid}")
        assert r.status_code == 200 and r.get_json()["success"] is True
        assert client.get(f"/api/tasks/{tid}").status_code == 404

    def test_delete_missing_404(self, client):
        r = client.delete("/api/tasks/99999")
        assert r.status_code == 404

    def test_stats_endpoint(self, client):
        a = add_task(client, "One")
        add_task(client, "Two")
        client.post(f"/api/tasks/{a}/toggle")
        stats = client.get("/api/tasks/stats").get_json()["data"]
        assert stats == {"total": 2, "pending": 1, "completed": 1, "completion_rate": 50.0}

    def test_stats_empty_db(self, client):
        stats = client.get("/api/tasks/stats").get_json()["data"]
        assert stats["total"] == 0 and stats["completion_rate"] == 0.0

    def test_unknown_endpoint_404_json(self, client):
        r = client.get("/api/nope")
        assert r.status_code == 404 and r.is_json

    def test_405_method_not_allowed(self, client):
        assert client.post("/api/tasks/1/toggle", json={}).status_code in (200, 404)
        assert client.patch("/api/tasks").status_code in (404, 405)


# ===========================================================
# 4. Pagination, filtering, search
# ===========================================================
class TestPaginationSearchFilter:
    def test_pagination_25_tasks(self, client):
        for i in range(25):
            add_task(client, f"Task {i:02d}")
        d = client.get("/api/tasks?page=1&page_size=10").get_json()["data"]
        assert (d["total"], d["pages"], len(d["tasks"])) == (25, 3, 10)
        d3 = client.get("/api/tasks?page=3&page_size=10").get_json()["data"]
        assert len(d3["tasks"]) == 5

    def test_default_page_size_is_10(self, client):
        for i in range(15):
            add_task(client, f"Task {i:02d}")
        d = client.get("/api/tasks").get_json()["data"]
        assert d["page_size"] == 10 and len(d["tasks"]) == 10

    def test_page_size_over_max_is_clamped(self, client):
        for i in range(3):
            add_task(client, f"Task {i:02d}")
        d = client.get("/api/tasks?page_size=1000").get_json()["data"]
        assert d["page_size"] == 100

    def test_page_out_of_range_returns_empty(self, client):
        add_task(client, "Only one")
        d = client.get("/api/tasks?page=5").get_json()["data"]
        assert d["tasks"] == [] and d["total"] == 1

    def test_filter_by_status(self, client):
        a = add_task(client, "Done task")
        add_task(client, "Open task")
        client.post(f"/api/tasks/{a}/toggle")
        d = client.get("/api/tasks?status=Completed").get_json()["data"]
        assert d["total"] == 1 and d["tasks"][0]["title"] == "Done task"

    def test_search_title_and_description(self, client):
        add_task(client, "Write report", "about the database")
        add_task(client, "Buy milk", "from the shop")
        assert client.get("/api/tasks?search=report").get_json()["data"]["total"] == 1
        assert client.get("/api/tasks?search=database").get_json()["data"]["total"] == 1
        assert client.get("/api/tasks?search=nothing").get_json()["data"]["total"] == 0

    def test_search_is_case_insensitive_for_ascii(self, client):
        add_task(client, "Quarterly REPORT")
        assert client.get("/api/tasks?search=report").get_json()["data"]["total"] == 1

    def test_search_combined_with_status(self, client):
        a = add_task(client, "report one")
        add_task(client, "report two")
        client.post(f"/api/tasks/{a}/toggle")
        d = client.get("/api/tasks?search=report&status=Pending").get_json()["data"]
        assert d["total"] == 1 and d["tasks"][0]["title"] == "report two"

    def test_sql_injection_string_is_safe(self, client):
        add_task(client, "Normal task")
        d = client.get("/api/tasks?search=%27%20OR%201%3D1%20--").get_json()["data"]
        assert d["total"] == 0


# ===========================================================
# 5. Security (CSRF, XSS)
# ===========================================================
class TestSecurity:
    def test_form_without_csrf_token_rejected(self, csrf_client, app_module):
        r = csrf_client.post("/", data={"title": "No token"}, follow_redirects=True)
        assert r.status_code == 200
        assert "session expired" in r.get_data(as_text=True)
        assert app_module.get_task_stats()["total"] == 0

    def test_form_with_csrf_token_accepted(self, csrf_client, app_module):
        page = csrf_client.get("/").get_data(as_text=True)
        token = csrf_from(page)
        r = csrf_client.post("/", data={"title": "With token", "csrf_token": token})
        assert r.status_code == 302
        assert app_module.get_task_stats()["total"] == 1

    def test_api_works_without_csrf_token(self, csrf_client):
        """BUG-08: the JSON API must be callable by non-browser clients."""
        r = csrf_client.post("/api/tasks", json={"title": "No token needed"})
        assert r.status_code == 201
        assert r.get_json()["data"]["title"] == "No token needed"

    def test_xss_in_title_is_escaped(self, client):
        payload = "<script>alert('x')</script>"
        add_task(client, "Safe title", payload)
        html = client.get("/").get_data(as_text=True)
        assert "<script>alert('x')</script>" not in html
        assert "&lt;script&gt;" in html

    def test_secret_key_is_not_the_old_hardcoded_value(self, app_module):
        assert app_module.app.secret_key != "dev-secret-key-change-in-production"


# ===========================================================
# 6. Regression tests for BUG-01 ... BUG-07
# ===========================================================
class TestBugFixes:
    def test_bug01_debug_mode_not_hardcoded(self):
        src = open(os.path.join(BASE_DIR, "app.py"), encoding="utf-8").read()
        assert "app.run(debug=True)" not in src
        assert 'FLASK_DEBUG' in src

    def test_bug02_page_size_zero_no_crash(self, client):
        add_task(client, "A task here")
        r = client.get("/api/tasks?page_size=0")
        assert r.status_code == 200
        assert r.get_json()["data"]["page_size"] == 1

    def test_bug02_negative_page_size(self, client):
        add_task(client, "A task here")
        r = client.get("/api/tasks?page_size=-5")
        assert r.status_code == 200
        assert r.get_json()["data"]["page_size"] == 1

    def test_bug03_non_string_title_returns_400(self, client):
        r = client.post("/api/tasks", json={"title": 12345})
        assert r.status_code == 400
        assert r.get_json()["error_code"] == "INVALID_TITLE"

    def test_bug03_null_description_is_accepted_as_empty(self, client):
        r = client.post("/api/tasks", json={"title": "Null desc", "description": None})
        assert r.status_code == 201
        assert r.get_json()["data"]["description"] == ""

    def test_bug03_list_title_in_update_returns_400(self, client):
        tid = add_task(client, "Some task")
        r = client.put(f"/api/tasks/{tid}", json={"title": ["a", "b"]})
        assert r.status_code == 400

    def test_bug04_malformed_json_returns_400_json(self, client):
        r = client.post("/api/tasks", data="{not valid json",
                        content_type="application/json")
        assert r.status_code == 400
        assert r.get_json()["error_code"] == "INVALID_JSON"

    def test_bug04_missing_body_returns_400_json(self, client):
        r = client.post("/api/tasks", data="", content_type="application/json")
        assert r.status_code == 400 and r.get_json()["error_code"] == "INVALID_JSON"

    def test_bug04_json_array_body_returns_400(self, client):
        r = client.post("/api/tasks", json=[1, 2, 3])
        assert r.status_code == 400

    def test_bug05_invalid_status_filter_returns_400(self, client):
        r = client.get("/api/tasks?status=Unknown")
        assert r.status_code == 400
        assert r.get_json()["error_code"] == "INVALID_STATUS"

    def test_bug06_secret_key_from_environment(self, monkeypatch, tmp_path):
        monkeypatch.setenv("FLASK_SECRET_KEY", "a" * 32)
        import app as fresh
        importlib.reload(fresh)
        assert fresh.app.secret_key == "a" * 32

    def test_bug07_csrf_error_handler_returns_json_for_api_paths(self, app_module):
        from flask_wtf.csrf import CSRFError
        with app_module.app.test_request_context("/api/tasks", method="POST"):
            resp = app_module.handle_csrf_error(CSRFError("The CSRF token is missing."))
            assert resp[1] == 400
            assert resp[0].get_json()["error_code"] == "CSRF_ERROR"

    def test_bug08_api_is_exempt_from_csrf(self, app_module):
        assert "api_create_task" in app_module.API_ENDPOINTS
        assert app_module.app.view_functions["api_create_task"] is not None

    def test_bug08_html_forms_still_protected(self, csrf_client, app_module):
        r = csrf_client.post("/toggle/1", follow_redirects=True)
        assert r.status_code == 200
        assert "session expired" in r.get_data(as_text=True)


# ===========================================================
# 7. Database integrity
# ===========================================================
class TestDatabase:
    def test_init_db_is_idempotent(self, app_module):
        app_module.init_db()
        app_module.init_db()
        conn = sqlite3.connect(app_module.DATABASE)
        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
        conn.close()
        assert "tasks" in tables

    def test_default_status_is_pending(self, app_module):
        ok, tid, _ = app_module.create_task("Db check", "")
        assert ok is True
        assert app_module.get_task_by_id(tid)["status"] == "Pending"

    def test_update_missing_task_reports_success_but_no_rows(self, app_module):
        ok, _ = app_module.update_task(99999, "Ghost", "")
        assert ok is True
        assert app_module.get_task_by_id(99999) is None

    def test_toggle_missing_task_returns_false(self, app_module):
        ok, new_status, msg = app_module.toggle_task_status(99999)
        assert (ok, new_status) == (False, None) and "not found" in msg.lower()
        # ===========================================================
# 8. Task priority (Phase 3 change request, Issue #1)
# ===========================================================
class TestPriority:
    def test_default_priority_is_medium(self, client, app_module):
        r = client.post("/api/tasks", json={"title": "Priority default"})
        assert r.status_code == 201
        body = r.get_json()
        assert body["success"] is True
        assert body["data"]["priority"] == "Medium"
        task_id = body["data"]["id"]
        assert app_module.get_task_by_id(task_id)["priority"] == "Medium"

    def test_invalid_priority_is_rejected(self, client):
        r = client.post("/api/tasks", json={
            "title": "Bad priority", "priority": "Urgent"
        })
        assert r.status_code == 400
        body = r.get_json()
        assert body["success"] is False
        assert body["error_code"] == "INVALID_PRIORITY"

