import base64
import hashlib
import hmac
import json
import time
from functools import wraps

from flask import Flask, jsonify, request
from mysql.connector import Error
from werkzeug.security import check_password_hash, generate_password_hash

from config import get_app_settings
from database import (
    fetch_card_by_id,
    fetch_user_by_email,
    fetch_user_by_id,
    format_database_error,
    get_db_connection,
    row_to_card,
    row_to_history,
    row_to_user,
)


app = Flask(__name__, static_folder="static", static_url_path="/static")

MAX_LENGTHS = {
    "question": 200,
    "answer": 5000,
    "category": 60,
    "name": 80,
    "email": 120,
}

HISTORY_ACTIONS = {"created", "viewed", "revealed", "mastered", "updated", "deleted"}


class TokenExpiredError(Exception):
    pass


class InvalidTokenError(Exception):
    pass


def json_error(message: str, status_code: int):
    response = jsonify({"error": message})
    response.status_code = status_code
    return response


def parse_boolean(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"true", "1", "yes", "on"}:
            return True
        if normalized in {"false", "0", "no", "off"}:
            return False
    raise ValueError("Value must be true or false.")


def b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def b64url_decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def sign_token(message: str, secret: str) -> str:
    digest = hmac.new(secret.encode("utf-8"), message.encode("ascii"), hashlib.sha256).digest()
    return b64url_encode(digest)


def create_token(user: dict) -> str:
    settings = get_app_settings()
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": str(user["id"]),
        "role": user["role"],
        "iat": now,
        "exp": now + settings["jwt_exp_hours"] * 3600,
    }
    encoded_header = b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    encoded_payload = b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    message = f"{encoded_header}.{encoded_payload}"
    return f"{message}.{sign_token(message, settings['jwt_secret'])}"


def decode_token(token: str) -> dict:
    try:
        encoded_header, encoded_payload, signature = token.split(".")
        message = f"{encoded_header}.{encoded_payload}"
        expected_signature = sign_token(message, get_app_settings()["jwt_secret"])
        if not hmac.compare_digest(signature, expected_signature):
            raise InvalidTokenError()
        payload = json.loads(b64url_decode(encoded_payload))
        if int(payload.get("exp", 0)) < int(time.time()):
            raise TokenExpiredError()
        return payload
    except TokenExpiredError:
        raise
    except Exception as exc:
        raise InvalidTokenError() from exc


def get_bearer_token() -> str | None:
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        return None
    return auth_header.split(" ", 1)[1].strip()


def auth_required(admin: bool = False):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            token = get_bearer_token()
            if not token:
                return json_error("Authentication required.", 401)

            try:
                payload = decode_token(token)
            except TokenExpiredError:
                return json_error("Session expired. Please log in again.", 401)
            except InvalidTokenError:
                return json_error("Invalid session token.", 401)

            connection = None
            cursor = None

            try:
                connection = get_db_connection()
                cursor = connection.cursor(dictionary=True)
                user = fetch_user_by_id(cursor, int(payload["sub"]))
                if not user or not bool(user["active"]):
                    return json_error("User account is inactive or no longer exists.", 401)
                if admin and user["role"] != "admin":
                    return json_error("Admin access required.", 403)
                request.current_user = user
            except (Error, ValueError) as exc:
                if isinstance(exc, Error):
                    return json_error(format_database_error(exc), 500)
                return json_error("Invalid session token.", 401)
            finally:
                if cursor:
                    cursor.close()
                if connection:
                    connection.close()

            return view(*args, **kwargs)

        return wrapped

    return decorator


def validate_card_payload(payload: dict, partial: bool = False) -> dict:
    if not isinstance(payload, dict):
        return {"error": "Request body must be a JSON object."}

    cleaned = {}

    for field_name in ("question", "answer", "category"):
        if field_name not in payload:
            if partial:
                continue
            return {"error": f"{field_name.capitalize()} is required."}

        value = str(payload.get(field_name, "")).strip()
        if not value:
            if field_name == "category":
                value = "General"
            else:
                return {"error": f"{field_name.capitalize()} cannot be empty."}

        if len(value) > MAX_LENGTHS[field_name]:
            return {"error": f"{field_name.capitalize()} must be {MAX_LENGTHS[field_name]} characters or fewer."}

        cleaned[field_name] = value

    if "mastered" in payload:
        try:
            cleaned["mastered"] = parse_boolean(payload["mastered"])
        except ValueError as exc:
            return {"error": str(exc)}

    if partial and not cleaned:
        return {"error": "No valid fields were provided."}

    return cleaned


def validate_auth_payload(payload: dict, login: bool = False) -> dict:
    if not isinstance(payload, dict):
        return {"error": "Request body must be a JSON object."}

    email = str(payload.get("email", "")).strip().lower()
    password = str(payload.get("password", ""))

    if not email or "@" not in email:
        return {"error": "A valid email is required."}
    if len(email) > MAX_LENGTHS["email"]:
        return {"error": "Email is too long."}
    if not password:
        return {"error": "Password is required."}
    if not login and len(password) < 8:
        return {"error": "Password must be at least 8 characters."}

    cleaned = {"email": email, "password": password}
    if not login:
        name = str(payload.get("name", "")).strip()
        if not name:
            return {"error": "Name is required."}
        if len(name) > MAX_LENGTHS["name"]:
            return {"error": "Name is too long."}
        cleaned["name"] = name

    return cleaned


def write_history(cursor, user_id: int, flashcard_id: int | None, action: str) -> None:
    cursor.execute(
        """
        INSERT INTO view_history (user_id, flashcard_id, action)
        VALUES (%s, %s, %s)
        """,
        (user_id, flashcard_id, action),
    )


def can_access_card(user: dict, card: dict) -> bool:
    return user["role"] == "admin" or card["user_id"] == user["id"]


@app.route("/")
def index():
    return app.send_static_file("index.html")


@app.route("/api/health", methods=["GET"])
def health_check():
    return jsonify({"status": "ok"})


@app.route("/api/auth/register", methods=["POST"])
def register():
    payload = request.get_json(silent=True) or {}
    validated = validate_auth_payload(payload, login=False)
    if "error" in validated:
        return json_error(validated["error"], 400)

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        connection.autocommit = True
        cursor = connection.cursor(dictionary=True)
        if fetch_user_by_email(cursor, validated["email"]):
            return json_error("An account with this email already exists.", 409)

        cursor.execute(
            """
            INSERT INTO users (name, email, password_hash, role)
            VALUES (%s, %s, %s, 'student')
            """,
            (
                validated["name"],
                validated["email"],
                generate_password_hash(validated["password"]),
            ),
        )
        user = fetch_user_by_id(cursor, cursor.lastrowid)
        return jsonify({"token": create_token(user), "user": row_to_user(user)}), 201
    except Error as exc:
        return json_error(format_database_error(exc), 500)
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


@app.route("/api/auth/login", methods=["POST"])
def login():
    payload = request.get_json(silent=True) or {}
    validated = validate_auth_payload(payload, login=True)
    if "error" in validated:
        return json_error(validated["error"], 400)

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        user = fetch_user_by_email(cursor, validated["email"])
        if not user or not check_password_hash(user["password_hash"], validated["password"]):
            return json_error("Email or password is incorrect.", 401)
        if not bool(user["active"]):
            return json_error("This account is inactive.", 403)
        return jsonify({"token": create_token(user), "user": row_to_user(user)})
    except Error as exc:
        return json_error(format_database_error(exc), 500)
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


@app.route("/api/me", methods=["GET"])
@auth_required()
def me():
    return jsonify(row_to_user(request.current_user))


@app.route("/api/cards", methods=["GET"])
@auth_required()
def get_cards():
    user = request.current_user
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        conditions = []
        params = []

        if user["role"] != "admin":
            conditions.append("f.user_id = %s")
            params.append(user["id"])

        category = (request.args.get("category") or "").strip()
        search = (request.args.get("search") or "").strip()
        mastered = request.args.get("mastered")

        if category and category.lower() != "all":
            conditions.append("f.category = %s")
            params.append(category)
        if search:
            like_value = f"%{search}%"
            conditions.append("(f.question LIKE %s OR f.answer LIKE %s OR f.category LIKE %s)")
            params.extend([like_value, like_value, like_value])
        if mastered and mastered.lower() != "all":
            try:
                mastered_value = parse_boolean(mastered)
            except ValueError as exc:
                return json_error(str(exc), 400)
            conditions.append("f.mastered = %s")
            params.append(mastered_value)

        query = """
            SELECT f.id, f.user_id, f.question, f.answer, f.category, f.mastered,
                   f.created_at, f.updated_at, u.name AS owner_name, u.email AS owner_email
            FROM flashcards f
            LEFT JOIN users u ON u.id = f.user_id
        """
        if conditions:
            query += " WHERE " + " AND ".join(conditions)
        query += " ORDER BY f.mastered ASC, f.updated_at DESC, f.id DESC"

        cursor.execute(query, tuple(params))
        return jsonify([row_to_card(row) for row in cursor.fetchall()])
    except Error as exc:
        return json_error(format_database_error(exc), 500)
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


@app.route("/api/cards", methods=["POST"])
@auth_required()
def create_card():
    user = request.current_user
    payload = request.get_json(silent=True) or {}
    validated = validate_card_payload(payload, partial=False)
    if "error" in validated:
        return json_error(validated["error"], 400)

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        connection.autocommit = True
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            INSERT INTO flashcards (user_id, question, answer, category, mastered)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (
                user["id"],
                validated["question"],
                validated["answer"],
                validated["category"],
                validated.get("mastered", False),
            ),
        )
        new_id = cursor.lastrowid
        write_history(cursor, user["id"], new_id, "created")
        card = fetch_card_by_id(cursor, new_id)
        return jsonify(row_to_card(card)), 201
    except Error as exc:
        return json_error(format_database_error(exc), 500)
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


@app.route("/api/cards/<int:card_id>", methods=["PUT"])
@auth_required()
def update_card(card_id: int):
    user = request.current_user
    payload = request.get_json(silent=True) or {}
    validated = validate_card_payload(payload, partial=True)
    if "error" in validated:
        return json_error(validated["error"], 400)

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        connection.autocommit = True
        cursor = connection.cursor(dictionary=True)

        existing = fetch_card_by_id(cursor, card_id)
        if not existing:
            return json_error("Card not found.", 404)
        if not can_access_card(user, existing):
            return json_error("You cannot modify this card.", 403)

        merged = {
            "question": validated.get("question", existing["question"]),
            "answer": validated.get("answer", existing["answer"]),
            "category": validated.get("category", existing["category"]),
            "mastered": validated.get("mastered", bool(existing["mastered"])),
        }

        cursor.execute(
            """
            UPDATE flashcards
            SET question = %s, answer = %s, category = %s, mastered = %s
            WHERE id = %s
            """,
            (
                merged["question"],
                merged["answer"],
                merged["category"],
                merged["mastered"],
                card_id,
            ),
        )
        history_action = "mastered" if merged["mastered"] and not bool(existing["mastered"]) else "updated"
        write_history(cursor, user["id"], card_id, history_action)
        updated = fetch_card_by_id(cursor, card_id)
        return jsonify(row_to_card(updated))
    except Error as exc:
        return json_error(format_database_error(exc), 500)
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


@app.route("/api/cards/<int:card_id>", methods=["DELETE"])
@auth_required()
def delete_card(card_id: int):
    user = request.current_user
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        connection.autocommit = True
        cursor = connection.cursor(dictionary=True)

        existing = fetch_card_by_id(cursor, card_id)
        if not existing:
            return json_error("Card not found.", 404)
        if not can_access_card(user, existing):
            return json_error("You cannot delete this card.", 403)

        write_history(cursor, user["id"], card_id, "deleted")
        cursor.execute("DELETE FROM flashcards WHERE id = %s", (card_id,))
        return jsonify({"message": "Card deleted successfully."})
    except Error as exc:
        return json_error(format_database_error(exc), 500)
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


@app.route("/api/history", methods=["GET"])
@auth_required()
def get_history():
    user = request.current_user
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        params = []
        query = """
            SELECT h.id, h.user_id, h.flashcard_id, h.action, h.created_at,
                   u.name AS user_name, u.email AS user_email,
                   f.question, f.category
            FROM view_history h
            LEFT JOIN users u ON u.id = h.user_id
            LEFT JOIN flashcards f ON f.id = h.flashcard_id
        """
        if user["role"] != "admin":
            query += " WHERE h.user_id = %s"
            params.append(user["id"])
        query += " ORDER BY h.created_at DESC, h.id DESC LIMIT 120"
        cursor.execute(query, tuple(params))
        return jsonify([row_to_history(row) for row in cursor.fetchall()])
    except Error as exc:
        return json_error(format_database_error(exc), 500)
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


@app.route("/api/history", methods=["POST"])
@auth_required()
def create_history():
    user = request.current_user
    payload = request.get_json(silent=True) or {}
    action = str(payload.get("action", "")).strip()
    card_id = payload.get("flashcard_id")
    if action not in {"viewed", "revealed"}:
        return json_error("Only viewed or revealed history can be recorded from the frontend.", 400)
    if not card_id:
        return json_error("flashcard_id is required.", 400)

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        connection.autocommit = True
        cursor = connection.cursor(dictionary=True)
        card = fetch_card_by_id(cursor, int(card_id))
        if not card:
            return json_error("Card not found.", 404)
        if not can_access_card(user, card):
            return json_error("You cannot record history for this card.", 403)
        write_history(cursor, user["id"], int(card_id), action)
        return jsonify({"message": "History recorded."}), 201
    except (Error, ValueError) as exc:
        if isinstance(exc, Error):
            return json_error(format_database_error(exc), 500)
        return json_error("flashcard_id must be a number.", 400)
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


@app.route("/api/history/<int:history_id>", methods=["DELETE"])
@auth_required(admin=True)
def delete_history(history_id: int):
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        connection.autocommit = True
        cursor = connection.cursor(dictionary=True)
        cursor.execute("DELETE FROM view_history WHERE id = %s", (history_id,))
        if cursor.rowcount == 0:
            return json_error("History row not found.", 404)
        return jsonify({"message": "History row deleted."})
    except Error as exc:
        return json_error(format_database_error(exc), 500)
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


@app.route("/api/history/<int:history_id>", methods=["PUT"])
@auth_required(admin=True)
def update_history(history_id: int):
    payload = request.get_json(silent=True) or {}
    action = str(payload.get("action", "")).strip()
    if action not in HISTORY_ACTIONS:
        return json_error("Invalid history action.", 400)

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        connection.autocommit = True
        cursor = connection.cursor(dictionary=True)
        cursor.execute("UPDATE view_history SET action = %s WHERE id = %s", (action, history_id))
        if cursor.rowcount == 0:
            return json_error("History row not found.", 404)
        return jsonify({"message": "History row updated."})
    except Error as exc:
        return json_error(format_database_error(exc), 500)
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


@app.route("/api/admin/users", methods=["GET"])
@auth_required(admin=True)
def get_users():
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT id, name, email, role, active, created_at
            FROM users
            ORDER BY created_at DESC, id DESC
            """
        )
        return jsonify([row_to_user(row) for row in cursor.fetchall()])
    except Error as exc:
        return json_error(format_database_error(exc), 500)
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


@app.route("/api/admin/users/<int:user_id>", methods=["PUT"])
@auth_required(admin=True)
def update_user(user_id: int):
    payload = request.get_json(silent=True) or {}
    name = str(payload.get("name", "")).strip()
    role = str(payload.get("role", "")).strip()
    active = payload.get("active")

    if not name or len(name) > MAX_LENGTHS["name"]:
        return json_error("A valid name is required.", 400)
    if role not in {"student", "admin"}:
        return json_error("Role must be student or admin.", 400)

    try:
        active_value = parse_boolean(active)
    except ValueError as exc:
        return json_error(str(exc), 400)

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        connection.autocommit = True
        cursor = connection.cursor(dictionary=True)
        target = fetch_user_by_id(cursor, user_id)
        if not target:
            return json_error("User not found.", 404)
        if user_id == request.current_user["id"] and not active_value:
            return json_error("You cannot deactivate your own admin account.", 400)
        cursor.execute(
            """
            UPDATE users
            SET name = %s, role = %s, active = %s
            WHERE id = %s
            """,
            (name, role, active_value, user_id),
        )
        updated = fetch_user_by_id(cursor, user_id)
        return jsonify(row_to_user(updated))
    except Error as exc:
        return json_error(format_database_error(exc), 500)
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


@app.route("/api/admin/users/<int:user_id>", methods=["DELETE"])
@auth_required(admin=True)
def delete_user(user_id: int):
    if user_id == request.current_user["id"]:
        return json_error("You cannot delete your own admin account.", 400)

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        connection.autocommit = True
        cursor = connection.cursor(dictionary=True)
        target = fetch_user_by_id(cursor, user_id)
        if not target:
            return json_error("User not found.", 404)
        cursor.execute("DELETE FROM view_history WHERE user_id = %s", (user_id,))
        cursor.execute("DELETE FROM flashcards WHERE user_id = %s", (user_id,))
        cursor.execute("DELETE FROM users WHERE id = %s", (user_id,))
        return jsonify({"message": "User and related records deleted."})
    except Error as exc:
        return json_error(format_database_error(exc), 500)
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


if __name__ == "__main__":
    app.run(debug=get_app_settings()["debug"])
