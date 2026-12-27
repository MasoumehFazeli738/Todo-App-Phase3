import os
import sqlite3
import logging
from datetime import datetime
from flask import Flask, flash, redirect, render_template, request, url_for, jsonify
from flask_wtf.csrf import CSRFProtect
from functools import wraps

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
app = Flask(__name__, template_folder=os.path.join(BASE_DIR, 'templates'), static_folder=os.path.join(BASE_DIR, 'static'))
_env_secret = os.environ.get("FLASK_SECRET_KEY")
if not _env_secret:
    # BUG-06 fix: never ship a hard-coded secret key. Generate an ephemeral one.
    _env_secret = os.urandom(32).hex()
    logging.getLogger(__name__).warning(
        "FLASK_SECRET_KEY is not set - using an ephemeral key. Sessions will not survive a restart."
    )
app.secret_key = _env_secret

# CSRF Protection
csrf = CSRFProtect(app)

# Disable CSRF for testing
if os.environ.get("TESTING"):
    app.config["WTF_CSRF_ENABLED"] = False

DATABASE = os.path.join(BASE_DIR, "tasks.db")

# ============ VALIDATION CONSTANTS ============
MIN_TITLE_LENGTH = 3
MAX_TITLE_LENGTH = 100
MAX_DESCRIPTION_LENGTH = 500

# ============ TASK STATUS CONSTANTS ============
STATUS_PENDING = "Pending"
STATUS_COMPLETED = "Completed"
VALID_STATUSES = [STATUS_PENDING, STATUS_COMPLETED]

# ============ TASK PRIORITY CONSTANTS ============
PRIORITY_LOW = "Low"
PRIORITY_MEDIUM = "Medium"
PRIORITY_HIGH = "High"
VALID_PRIORITIES = [PRIORITY_LOW, PRIORITY_MEDIUM, PRIORITY_HIGH]
DEFAULT_PRIORITY = PRIORITY_MEDIUM

# ============ PAGINATION CONSTANTS ============
DEFAULT_PAGE_SIZE = 10
MAX_PAGE_SIZE = 100

# ============ LOGGING SETUP ============
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# ============ RESPONSE HELPERS ============
def success_response(data, message="Success", status_code=200):
    """Create a standardized success response."""
    return jsonify({
        "success": True,
        "message": message,
        "data": data
    }), status_code

def error_response(message, status_code=400, error_code=None):
    """Create a standardized error response."""
    response = {
        "success": False,
        "message": message
    }
    if error_code:
        response["error_code"] = error_code
    return jsonify(response), status_code

def task_to_dict(task):
    """Convert a task row to a dictionary."""
    return {
        "id": task["id"],
        "title": task["title"],
        "description": task["description"],
        "status": task["status"],
        "priority": task["priority"],
        "created_at": task["created_at"],
        "is_completed": task["status"] == STATUS_COMPLETED
    }

def _as_string(value, field_name="field"):
    """Coerce a JSON value to a string, rejecting non-scalar types.

    Returns:
        tuple: (value: str, type_error: bool)
    """
    if value is None:
        return "", False
    if isinstance(value, str):
        return value, False
    return "", True
# ============ DECORATORS ============
def handle_errors(f):
    """Decorator to handle exceptions in routes."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        try:
            return f(*args, **kwargs)
        except sqlite3.Error as e:
            logger.error(f"Database error in {f.__name__}: {e}")
            return error_response("Database error occurred", 500, "DB_ERROR")
        except Exception as e:
            logger.error(f"Unexpected error in {f.__name__}: {e}")
            return error_response("An unexpected error occurred", 500, "INTERNAL_ERROR")
    return decorated_function

# ============ DATABASE FUNCTIONS ============
def get_db_connection():
    """Get database connection with error handling.
    
    Returns:
        sqlite3.Connection: Database connection with row factory set
    """
    try:
        conn = sqlite3.connect(DATABASE)
        conn.row_factory = sqlite3.Row
        return conn
    except sqlite3.Error as e:
        logger.error(f"Database connection error: {e}")
        raise

def init_db():
    """Initialize database schema and apply pending migrations."""
    try:
        conn = get_db_connection()
        try:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    description TEXT,
                    status TEXT DEFAULT 'Pending',
                    priority TEXT NOT NULL DEFAULT 'Medium',
                    created_at TEXT NOT NULL
                )
            """)
            # Migration for databases created before v1.1.0
            columns = [row["name"] for row in conn.execute("PRAGMA table_info(tasks)").fetchall()]
            if "priority" not in columns:
                conn.execute("ALTER TABLE tasks ADD COLUMN priority TEXT NOT NULL DEFAULT 'Medium'")
                logger.info("Migration applied: 'priority' column added to tasks")
            conn.commit()
            logger.info("Database initialized successfully")
        finally:
            conn.close()
    except sqlite3.Error as e:
        logger.error(f"Database initialization error: {e}")
        raise
# ============ VALIDATION FUNCTIONS ============
def validate_title(title):
    """Validate task title.
    
    Args:
        title (str): Task title string
        
    Returns:
        tuple: (is_valid: bool, error_message: str or None)
    """
    if not title or len(title.strip()) == 0:
        return False, "Task title cannot be empty!"
    
    if len(title) < MIN_TITLE_LENGTH:
        return False, f"Task title must be at least {MIN_TITLE_LENGTH} characters long!"
    
    if len(title) > MAX_TITLE_LENGTH:
        return False, f"Task title cannot exceed {MAX_TITLE_LENGTH} characters! (Current: {len(title)})"
    
    return True, None

def validate_description(description):
    """Validate task description.
    
    Args:
        description (str): Task description string
        
    Returns:
        tuple: (is_valid: bool, error_message: str or None)
    """
    if description is None or description.strip() == "":
        return True, None
    
    if len(description) > MAX_DESCRIPTION_LENGTH:
        return False, f"Task description cannot exceed {MAX_DESCRIPTION_LENGTH} characters! (Current: {len(description)})"
    
    return True, None

def validate_status(status):
    """Validate task status.
    
    Args:
        status (str): Task status string
        
    Returns:
        tuple: (is_valid: bool, error_message: str or None)
    """
    if status not in VALID_STATUSES:
        return False, f"Invalid status. Must be one of: {', '.join(VALID_STATUSES)}"
    return True, None

def validate_priority(priority):
    """Validate task priority.

    Args:
        priority (str): Task priority string

    Returns:
        tuple: (is_valid: bool, error_message: str or None)
    """
    if priority not in VALID_PRIORITIES:
        return False, f"Invalid priority. Must be one of: {', '.join(VALID_PRIORITIES)}"
    return True, None

# ============ DATABASE OPERATION FUNCTIONS ============
def get_task_by_id(task_id):
    """Safely get a task by ID.
    
    Args:
        task_id (int): Task ID
        
    Returns:
        sqlite3.Row or None: Task row if found, None otherwise
    """
    try:
        conn = get_db_connection()
        try:
            task = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        finally:
            conn.close()
        
        if not task:
            logger.warning(f"Task not found: {task_id}")
            return None
        return task
    except sqlite3.Error as e:
        logger.error(f"Database error while fetching task {task_id}: {e}")
        return None

def get_all_tasks(page=1, page_size=DEFAULT_PAGE_SIZE, status_filter=None, search_query=None):
    """Get tasks with pagination, filtering and search.
    
    Args:
        page (int): Page number (1-indexed)
        page_size (int): Number of tasks per page
        status_filter (str): Filter by status (None for all)
        search_query (str): Search in title and description
        
    Returns:
        dict: {'tasks': list, 'total': int, 'page': int, 'page_size': int, 'pages': int}
    """
    try:
        # Validate pagination parameters
        page = max(1, int(page))
        # BUG-02 fix: page_size must be clamped to 1..MAX_PAGE_SIZE (0 caused ZeroDivisionError)
        page_size = max(1, min(int(page_size), MAX_PAGE_SIZE))
        
        conn = get_db_connection()
        try:
            query = "SELECT * FROM tasks WHERE 1=1"
            params = []
            
            # Apply status filter
            if status_filter and status_filter in VALID_STATUSES:
                query += " AND status = ?"
                params.append(status_filter)
            
            # Apply search query
            if search_query:
                query += " AND (title LIKE ? OR description LIKE ?)"
                search_term = f"%{search_query}%"
                params.extend([search_term, search_term])
            
            # Get total count
            count_query = f"SELECT COUNT(*) as count FROM tasks WHERE 1=1"
            if status_filter and status_filter in VALID_STATUSES:
                count_query += " AND status = ?"
            if search_query:
                count_query += " AND (title LIKE ? OR description LIKE ?)"
            
            total = conn.execute(count_query, params).fetchone()["count"]
            
            # Calculate pagination
            total_pages = (total + page_size - 1) // page_size
            offset = (page - 1) * page_size
            
            # Get tasks with pagination
            query += " ORDER BY id DESC LIMIT ? OFFSET ?"
            params.extend([page_size, offset])
            
            tasks = conn.execute(query, params).fetchall()
            
            return {
                "tasks": [task_to_dict(task) for task in tasks],
                "total": total,
                "page": page,
                "page_size": page_size,
                "pages": total_pages
            }
        finally:
            conn.close()
    except sqlite3.Error as e:
        logger.error(f"Database error while fetching tasks: {e}")
        return {
            "tasks": [],
            "total": 0,
            "page": 1,
            "page_size": page_size,
            "pages": 0
        }

def get_task_stats():
    """Get statistics about tasks.
    
    Returns:
        dict: {'total': int, 'pending': int, 'completed': int, 'completion_rate': float}
    """
    try:
        conn = get_db_connection()
        try:
            total = conn.execute("SELECT COUNT(*) as count FROM tasks").fetchone()["count"]
            pending = conn.execute("SELECT COUNT(*) as count FROM tasks WHERE status = ?", 
                                  (STATUS_PENDING,)).fetchone()["count"]
            completed = conn.execute("SELECT COUNT(*) as count FROM tasks WHERE status = ?", 
                                    (STATUS_COMPLETED,)).fetchone()["count"]
            
            completion_rate = (completed / total * 100) if total > 0 else 0
            
            return {
                "total": total,
                "pending": pending,
                "completed": completed,
                "completion_rate": round(completion_rate, 2)
            }
        finally:
            conn.close()
    except sqlite3.Error as e:
        logger.error(f"Database error while getting stats: {e}")
        return {
            "total": 0,
            "pending": 0,
            "completed": 0,
            "completion_rate": 0
        }

def create_task(title, description, priority=DEFAULT_PRIORITY):
    """Create a new task.

    Args:
        title (str): Task title
        description (str): Task description
        priority (str): Task priority (Low / Medium / High)

    Returns:
        tuple: (success: bool, task_id: int or None, message: str)
    """
    created_at = datetime.now().strftime("%Y-%m-%d %H:%M")
    try:
        conn = get_db_connection()
        try:
            cursor = conn.execute(
                "INSERT INTO tasks (title, description, priority, created_at) VALUES (?, ?, ?, ?)",
                (title, description, priority, created_at)
            )
            conn.commit()
            task_id = cursor.lastrowid
            logger.info(f"Task created: ID={task_id}, Title={title[:30]}...")
            return True, task_id, "Task created successfully"
        finally:
            conn.close()
    except sqlite3.Error as e:
        logger.error(f"Database error while creating task: {e}")
        return False, None, "Error creating task"


def update_task(task_id, title, description, priority=None):
    """Update an existing task.

    Args:
        task_id (int): Task ID
        title (str): New task title
        description (str): New task description
        priority (str or None): New priority; None keeps the current value

    Returns:
        tuple: (success: bool, message: str)
    """
    try:
        conn = get_db_connection()
        try:
            if priority is None:
                conn.execute(
                    "UPDATE tasks SET title = ?, description = ? WHERE id = ?",
                    (title, description, task_id)
                )
            else:
                conn.execute(
                    "UPDATE tasks SET title = ?, description = ?, priority = ? WHERE id = ?",
                    (title, description, priority, task_id)
                )
            conn.commit()
            logger.info(f"Task updated: ID={task_id}, Title={title[:30]}...")
            return True, "Task updated successfully"
        finally:
            conn.close()
    except sqlite3.Error as e:
        logger.error(f"Database error while updating task {task_id}: {e}")
        return False, "Error updating task"

def toggle_task_status(task_id):
    """Toggle task status between Pending and Completed.
    
    Args:
        task_id (int): Task ID
        
    Returns:
        tuple: (success: bool, new_status: str or None, message: str)
    """
    try:
        conn = get_db_connection()
        try:
            task = conn.execute("SELECT status FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if not task:
                logger.warning(f"Task not found for toggle: {task_id}")
                return False, None, "Task not found"
            
            new_status = STATUS_COMPLETED if task["status"] == STATUS_PENDING else STATUS_PENDING
            conn.execute("UPDATE tasks SET status = ? WHERE id = ?", (new_status, task_id))
            conn.commit()
            logger.info(f"Task status toggled: ID={task_id}, New Status={new_status}")
            return True, new_status, f"Task status updated to {new_status}"
        finally:
            conn.close()
    except sqlite3.Error as e:
        logger.error(f"Database error while toggling task {task_id}: {e}")
        return False, None, "Error updating task status"

def delete_task(task_id):
    """Delete a task.
    
    Args:
        task_id (int): Task ID
        
    Returns:
        tuple: (success: bool, message: str)
    """
    try:
        conn = get_db_connection()
        try:
            cursor = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
            conn.commit()
            if cursor.rowcount > 0:
                logger.info(f"Task deleted: {task_id}")
                return True, "Task deleted successfully"
            else:
                logger.warning(f"Task not found for deletion: {task_id}")
                return False, "Task not found"
        finally:
            conn.close()
    except sqlite3.Error as e:
        logger.error(f"Database error while deleting task {task_id}: {e}")
        return False, "Error deleting task"
# ============ ROUTES - HTML PAGES ============
@app.route("/", methods=["GET", "POST"])
def index():
    """Home page - display tasks and add new task."""
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()

        # Validate title
        is_valid, error_msg = validate_title(title)
        if not is_valid:
            logger.warning(f"Invalid title submission: {error_msg}")
            flash(error_msg, "error")
            return redirect(url_for("index"))

        # Validate description
        is_valid, error_msg = validate_description(description)
        if not is_valid:
            logger.warning(f"Invalid description submission: {error_msg}")
            flash(error_msg, "error")
            return redirect(url_for("index"))

        # Validate priority (defaults to Medium when not supplied)
        priority = request.form.get("priority", DEFAULT_PRIORITY).strip()
        is_valid, error_msg = validate_priority(priority)
        if not is_valid:
            logger.warning(f"Invalid priority submission: {error_msg}")
            flash(error_msg, "error")
            return redirect(url_for("index"))

        # Create task
        success, task_id, message = create_task(title, description, priority)

        if success:
            flash("Task added successfully!", "success")
        else:
            flash("Error adding task. Please try again.", "error")

        return redirect(url_for("index"))

    # GET request - display all tasks
    page = request.args.get("page", 1, type=int)
    status_filter = request.args.get("status", None)
    search_query = request.args.get("search", None)
    
    result = get_all_tasks(page=page, status_filter=status_filter, search_query=search_query)
    stats = get_task_stats()
    
    return render_template("index.html", 
                         tasks=result["tasks"],
                         total=result["total"],
                         page=result["page"],
                         pages=result["pages"],
                         status_filter=status_filter,
                         search_query=search_query,
                         stats=stats)

@app.route("/edit/<int:task_id>", methods=["GET", "POST"])
def edit_task(task_id):
    """Edit a task."""
    task = get_task_by_id(task_id)
    if not task:
        flash("Task not found!", "error")
        return redirect(url_for("index"))

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()

        # Validate title
        is_valid, error_msg = validate_title(title)
        if not is_valid:
            logger.warning(f"Invalid title update attempt: {error_msg}")
            flash(error_msg, "error")
            return render_template("edit.html", task=task_to_dict(task))

        # Validate description
        is_valid, error_msg = validate_description(description)
        if not is_valid:
            logger.warning(f"Invalid description update attempt: {error_msg}")
            flash(error_msg, "error")
            return render_template("edit.html", task=task_to_dict(task))

        # Validate priority
        priority = request.form.get("priority", DEFAULT_PRIORITY).strip()
        is_valid, error_msg = validate_priority(priority)
        if not is_valid:
            logger.warning(f"Invalid priority update attempt: {error_msg}")
            flash(error_msg, "error")
            return render_template("edit.html", task=task_to_dict(task))

        # Update task
        success, message = update_task(task_id, title, description, priority)

        if success:
            flash("Task updated successfully!", "success")
            return redirect(url_for("index"))
        else:
            flash("Error updating task. Please try again.", "error")
            return render_template("edit.html", task=task_to_dict(task))

    return render_template("edit.html", task=task_to_dict(task))
# ============ API ROUTES - JSON ENDPOINTS ============
@app.route("/api/tasks", methods=["GET"])
@handle_errors
def api_get_tasks():
    """Get all tasks with pagination, filtering and search (JSON API)."""
    page = request.args.get("page", 1, type=int)
    page_size = request.args.get("page_size", DEFAULT_PAGE_SIZE, type=int)
    status_filter = request.args.get("status", None)
    search_query = request.args.get("search", None)

    # BUG-05 fix: reject unknown status values instead of silently ignoring them
    if status_filter is not None:
        is_valid, error_msg = validate_status(status_filter)
        if not is_valid:
            return error_response(error_msg, 400, "INVALID_STATUS")
    
    result = get_all_tasks(page=page, page_size=page_size, 
                           status_filter=status_filter, search_query=search_query)
    
    return success_response(result, "Tasks retrieved successfully")

@app.route("/api/tasks/stats", methods=["GET"])
@handle_errors
def api_get_stats():
    """Get task statistics (JSON API)."""
    stats = get_task_stats()
    return success_response(stats, "Statistics retrieved successfully")

@app.route("/api/tasks", methods=["POST"])
@handle_errors
def api_create_task():
    """Create a new task (JSON API)."""
    # BUG-04 fix: malformed JSON must return 400, not a 500
    data = request.get_json(silent=True)
    if data is None or not isinstance(data, dict):
        return error_response("Request body must be a valid JSON object", 400, "INVALID_JSON")

    # BUG-03 fix: non-string values (numbers, lists, null) must not raise AttributeError
    title, type_error = _as_string(data.get("title", ""))
    if type_error:
        return error_response("Field 'title' must be a string", 400, "INVALID_TITLE")
    description, type_error = _as_string(data.get("description", ""))
    if type_error:
        return error_response("Field 'description' must be a string", 400, "INVALID_DESCRIPTION")
    title = title.strip()
    description = description.strip()
    
    # Validate title
    is_valid, error_msg = validate_title(title)
    if not is_valid:
        return error_response(error_msg, 400, "INVALID_TITLE")
    
    # Validate description
    is_valid, error_msg = validate_description(description)
    if not is_valid:
        return error_response(error_msg, 400, "INVALID_DESCRIPTION")
    
    # Priority: optional, defaults to Medium
    raw_priority = data.get("priority", DEFAULT_PRIORITY)
    priority, type_error = _as_string(raw_priority)
    if type_error:
        return error_response("Field 'priority' must be a string", 400, "INVALID_PRIORITY")
    priority = priority.strip()

    # Validate priority
    is_valid, error_msg = validate_priority(priority)
    if not is_valid:
        return error_response(error_msg, 400, "INVALID_PRIORITY")

    # Create task
    success, task_id, message = create_task(title, description, priority)

    if success:
        task = get_task_by_id(task_id)
        return success_response(task_to_dict(task), message, 201)
    else:
        return error_response(message, 500, "CREATE_ERROR")

@app.route("/api/tasks/<int:task_id>", methods=["GET"])
@handle_errors
def api_get_task(task_id):
    """Get a specific task (JSON API)."""
    task = get_task_by_id(task_id)
    if not task:
        return error_response("Task not found", 404, "NOT_FOUND")
    
    return success_response(task_to_dict(task), "Task retrieved successfully")

@app.route("/api/tasks/<int:task_id>", methods=["PUT"])
@handle_errors
def api_update_task(task_id):
    """Update a task (JSON API)."""
    task = get_task_by_id(task_id)
    if not task:
        return error_response("Task not found", 404, "NOT_FOUND")
    
    # BUG-04 fix: malformed JSON must return 400, not a 500
    data = request.get_json(silent=True)
    if data is None or not isinstance(data, dict):
        return error_response("Request body must be a valid JSON object", 400, "INVALID_JSON")

    # BUG-03 fix: non-string values must not raise AttributeError
    raw_title = data.get("title", task["title"])
    raw_description = data.get("description", task["description"])
    title, type_error = _as_string(raw_title)
    if type_error:
        return error_response("Field 'title' must be a string", 400, "INVALID_TITLE")
    description, type_error = _as_string(raw_description)
    if type_error:
        return error_response("Field 'description' must be a string", 400, "INVALID_DESCRIPTION")
    title = title.strip()
    description = description.strip()
    
    # Validate title
    is_valid, error_msg = validate_title(title)
    if not is_valid:
        return error_response(error_msg, 400, "INVALID_TITLE")
    
    # Validate description
    is_valid, error_msg = validate_description(description)
    if not is_valid:
        return error_response(error_msg, 400, "INVALID_DESCRIPTION")
    
    # Priority: optional, keeps the current value when omitted
    raw_priority = data.get("priority", task["priority"])
    priority, type_error = _as_string(raw_priority)
    if type_error:
        return error_response("Field 'priority' must be a string", 400, "INVALID_PRIORITY")
    priority = priority.strip()

    # Validate priority
    is_valid, error_msg = validate_priority(priority)
    if not is_valid:
        return error_response(error_msg, 400, "INVALID_PRIORITY")

    # Update task
    success, message = update_task(task_id, title, description, priority)

    if success:
        updated_task = get_task_by_id(task_id)
        return success_response(task_to_dict(updated_task), message)
    else:
        return error_response(message, 500, "UPDATE_ERROR")

@app.route("/api/tasks/<int:task_id>/toggle", methods=["POST"])
@handle_errors
def api_toggle_task(task_id):
    """Toggle task status (JSON API)."""
    if not get_task_by_id(task_id):
        return error_response("Task not found", 404, "NOT_FOUND")
    
    success, new_status, message = toggle_task_status(task_id)
    if success:
        updated_task = get_task_by_id(task_id)
        return success_response(task_to_dict(updated_task), message)
    else:
        return error_response(message, 500, "TOGGLE_ERROR")

@app.route("/api/tasks/<int:task_id>", methods=["DELETE"])
@handle_errors
def api_delete_task(task_id):
    """Delete a task (JSON API)."""
    success, message = delete_task(task_id)
    if success:
        return success_response(None, message)
    else:
        return error_response(message, 404 if "not found" in message.lower() else 500, "DELETE_ERROR")
# ============ FORM-BASED ROUTES (For HTML Forms) ============
@app.route("/toggle/<int:task_id>", methods=["POST"])
def toggle_task(task_id):
    """Toggle task status (HTML form)."""
    if not get_task_by_id(task_id):
        flash("Task not found!", "error")
        return redirect(url_for("index"))

    success, new_status, message = toggle_task_status(task_id)
    if success:
        flash(f"Task status updated to {new_status}!", "success")
    else:
        flash("Error updating task status. Please try again.", "error")

    return redirect(url_for("index"))

@app.route("/delete/<int:task_id>", methods=["POST"])
def delete_task_route(task_id):
    """Delete a task (HTML form)."""
    success, message = delete_task(task_id)
    if success:
        flash("Task deleted successfully!", "success")
    else:
        flash("Task not found!", "error")

    return redirect(url_for("index"))

# ============ ERROR HANDLERS ============
from flask_wtf.csrf import CSRFError


@app.errorhandler(CSRFError)
def handle_csrf_error(error):
    """BUG-07 fix: return JSON for API requests when the CSRF token is missing/invalid."""
    logger.warning(f"CSRF error on {request.path}: {error.description}")
    if request.path.startswith("/api/"):
        return error_response("CSRF token missing or invalid", 400, "CSRF_ERROR")
    flash("Your session expired. Please reload the page and try again.", "error")
    return redirect(request.referrer or url_for("index"))


@app.errorhandler(404)
def not_found(error):
    """Handle 404 errors."""
    logger.warning(f"404 error: {request.path}")
    if request.path.startswith("/api/"):
        return error_response("Endpoint not found", 404, "NOT_FOUND")
    flash("Page not found!", "error")
    return redirect(url_for("index"))

@app.errorhandler(500)
def server_error(error):
    """Handle 500 errors."""
    logger.error(f"500 error: {error}")
    if request.path.startswith("/api/"):
        return error_response("Server error occurred", 500, "INTERNAL_ERROR")
    flash("Server error occurred. Please try again.", "error")
    return redirect(url_for("index"))

# ============ CSRF EXEMPTIONS FOR THE JSON API ============
# BUG-08 fix: the JSON API is stateless and does not use browser cookies for
# authentication, so a CSRF token is neither available nor meaningful for API
# clients (curl, Postman, other services). CSRF protection stays enabled for
# every HTML form route. Without this exemption every POST/PUT/DELETE to
# /api/ was rejected with 400 CSRF_ERROR, which broke the documented API.
API_ENDPOINTS = (
    "api_get_tasks", "api_get_stats", "api_create_task", "api_get_task",
    "api_update_task", "api_toggle_task", "api_delete_task",
)
for _endpoint in API_ENDPOINTS:
    csrf.exempt(app.view_functions[_endpoint])

# ============ APP INITIALIZATION ============
if __name__ == "__main__":
    init_db()
    # BUG-01 fix: debug mode must be opt-in (FLASK_DEBUG=1), never hard-coded on.
    debug_mode = os.environ.get("FLASK_DEBUG", "0") == "1"
    app.run(debug=debug_mode, host=os.environ.get("APP_HOST", "127.0.0.1"),
            port=int(os.environ.get("APP_PORT", "5000")))
