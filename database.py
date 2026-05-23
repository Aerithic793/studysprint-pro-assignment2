from datetime import datetime

import mysql.connector
from mysql.connector import Error
from werkzeug.security import generate_password_hash

from config import get_app_settings, get_db_settings


DEFAULT_USERS = [
    {
        "name": "Admin User",
        "email": "admin@studysprint.local",
        "password": "admin12345",
        "role": "admin",
    },
    {
        "name": "Demo Student",
        "email": "student@studysprint.local",
        "password": "student12345",
        "role": "student",
    },
]

SAMPLE_CARDS = [
    (
        "What does CRUD stand for?",
        "Create, Read, Update, and Delete.",
        "Web Basics",
        False,
    ),
    (
        "Why is a single-page app useful for this assignment?",
        "It keeps interactions on one page and updates data dynamically without full page reloads.",
        "Frontend",
        False,
    ),
    (
        "What SQL command adds a new record?",
        "INSERT INTO table_name (...) VALUES (...);",
        "Database",
        False,
    ),
    (
        "Which CSS layout is useful for responsive dashboards?",
        "CSS Grid is ideal for two-dimensional layouts that need rows and columns.",
        "CSS",
        False,
    ),
    (
        "What does fetch() return before the response body is read?",
        "It returns a Promise that resolves to a Response object.",
        "JavaScript",
        False,
    ),
    (
        "When should a flashcard be marked mastered?",
        "When you can recall the answer quickly and accurately without hesitation.",
        "Study Skills",
        True,
    ),
]


def get_db_connection(include_database: bool = True):
    return mysql.connector.connect(**get_db_settings(include_database))


def isoformat(value):
    if isinstance(value, datetime):
        return value.isoformat()
    return value


def row_to_user(row: dict) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "email": row["email"],
        "role": row["role"],
        "active": bool(row["active"]),
        "created_at": isoformat(row.get("created_at")),
    }


def row_to_card(row: dict) -> dict:
    return {
        "id": row["id"],
        "user_id": row.get("user_id"),
        "owner_name": row.get("owner_name"),
        "owner_email": row.get("owner_email"),
        "question": row["question"],
        "answer": row["answer"],
        "category": row["category"],
        "mastered": bool(row["mastered"]),
        "created_at": isoformat(row.get("created_at")),
        "updated_at": isoformat(row.get("updated_at")),
    }


def row_to_history(row: dict) -> dict:
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "user_name": row.get("user_name"),
        "user_email": row.get("user_email"),
        "flashcard_id": row.get("flashcard_id"),
        "question": row.get("question"),
        "category": row.get("category"),
        "action": row["action"],
        "created_at": isoformat(row.get("created_at")),
    }


def fetch_card_by_id(cursor, card_id: int):
    cursor.execute(
        """
        SELECT f.id, f.user_id, f.question, f.answer, f.category, f.mastered,
               f.created_at, f.updated_at, u.name AS owner_name, u.email AS owner_email
        FROM flashcards f
        LEFT JOIN users u ON u.id = f.user_id
        WHERE f.id = %s
        """,
        (card_id,),
    )
    return cursor.fetchone()


def fetch_user_by_id(cursor, user_id: int):
    cursor.execute(
        """
        SELECT id, name, email, password_hash, role, active, created_at
        FROM users
        WHERE id = %s
        """,
        (user_id,),
    )
    return cursor.fetchone()


def fetch_user_by_email(cursor, email: str):
    cursor.execute(
        """
        SELECT id, name, email, password_hash, role, active, created_at
        FROM users
        WHERE email = %s
        """,
        (email,),
    )
    return cursor.fetchone()


def column_exists(cursor, table_name: str, column_name: str) -> bool:
    cursor.execute(
        """
        SELECT COUNT(*)
        FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = %s
          AND COLUMN_NAME = %s
        """,
        (table_name, column_name),
    )
    return cursor.fetchone()[0] > 0


def index_exists(cursor, table_name: str, index_name: str) -> bool:
    cursor.execute(
        """
        SELECT COUNT(*)
        FROM information_schema.STATISTICS
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = %s
          AND INDEX_NAME = %s
        """,
        (table_name, index_name),
    )
    return cursor.fetchone()[0] > 0


def ensure_database_setup() -> None:
    db_name = get_app_settings()["db_name"]

    server_connection = get_db_connection(include_database=False)
    server_connection.autocommit = True
    server_cursor = server_connection.cursor()

    try:
        server_cursor.execute(
            f"CREATE DATABASE IF NOT EXISTS `{db_name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
        )
    finally:
        server_cursor.close()
        server_connection.close()

    app_connection = get_db_connection(include_database=True)
    app_connection.autocommit = True
    app_cursor = app_connection.cursor()

    try:
        app_cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INT AUTO_INCREMENT PRIMARY KEY,
                name VARCHAR(80) NOT NULL,
                email VARCHAR(120) NOT NULL UNIQUE,
                password_hash VARCHAR(255) NOT NULL,
                role ENUM('student', 'admin') NOT NULL DEFAULT 'student',
                active BOOLEAN NOT NULL DEFAULT TRUE,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        app_cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS flashcards (
                id INT AUTO_INCREMENT PRIMARY KEY,
                user_id INT NULL,
                question VARCHAR(200) NOT NULL,
                answer TEXT NOT NULL,
                category VARCHAR(60) NOT NULL DEFAULT 'General',
                mastered BOOLEAN NOT NULL DEFAULT FALSE,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
            )
            """
        )
        if not column_exists(app_cursor, "flashcards", "user_id"):
            app_cursor.execute("ALTER TABLE flashcards ADD COLUMN user_id INT NULL AFTER id")
        if not column_exists(app_cursor, "flashcards", "updated_at"):
            app_cursor.execute(
                """
                ALTER TABLE flashcards
                ADD COLUMN updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                ON UPDATE CURRENT_TIMESTAMP
                """
            )
        if not index_exists(app_cursor, "flashcards", "idx_flashcards_user_id"):
            app_cursor.execute("CREATE INDEX idx_flashcards_user_id ON flashcards (user_id)")
        app_cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS view_history (
                id INT AUTO_INCREMENT PRIMARY KEY,
                user_id INT NOT NULL,
                flashcard_id INT NULL,
                action ENUM('created', 'viewed', 'revealed', 'mastered', 'updated', 'deleted') NOT NULL,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                INDEX idx_history_user_id (user_id),
                INDEX idx_history_flashcard_id (flashcard_id)
            )
            """
        )
    finally:
        app_cursor.close()
        app_connection.close()


def seed_sample_data() -> dict:
    connection = get_db_connection(include_database=True)
    connection.autocommit = True
    cursor = connection.cursor(dictionary=True)

    inserted_users = 0
    inserted_cards = 0
    inserted_history = 0

    try:
        for user in DEFAULT_USERS:
            cursor.execute("SELECT id FROM users WHERE email = %s", (user["email"],))
            if cursor.fetchone():
                continue
            cursor.execute(
                """
                INSERT INTO users (name, email, password_hash, role)
                VALUES (%s, %s, %s, %s)
                """,
                (
                    user["name"],
                    user["email"],
                    generate_password_hash(user["password"]),
                    user["role"],
                ),
            )
            inserted_users += 1

        demo_user = fetch_user_by_email(cursor, "student@studysprint.local")
        if demo_user:
            cursor.execute(
                "UPDATE flashcards SET user_id = %s WHERE user_id IS NULL",
                (demo_user["id"],),
            )

            for question, answer, category, mastered in SAMPLE_CARDS:
                cursor.execute(
                    """
                    SELECT id
                    FROM flashcards
                    WHERE question = %s AND user_id = %s
                    LIMIT 1
                    """,
                    (question, demo_user["id"]),
                )
                if cursor.fetchone():
                    continue

                cursor.execute(
                    """
                    INSERT INTO flashcards (user_id, question, answer, category, mastered)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (demo_user["id"], question, answer, category, mastered),
                )
                card_id = cursor.lastrowid
                inserted_cards += 1
                cursor.execute(
                    """
                    INSERT INTO view_history (user_id, flashcard_id, action)
                    VALUES (%s, %s, 'created')
                    """,
                    (demo_user["id"], card_id),
                )
                inserted_history += 1

        return {
            "users": inserted_users,
            "flashcards": inserted_cards,
            "history": inserted_history,
        }
    finally:
        cursor.close()
        connection.close()


def seed_sample_cards() -> int:
    return seed_sample_data()["flashcards"]


def format_database_error(exc: Error) -> str:
    return (
        f"Database error: {exc}. Check the MySQL values in .env, make sure the MySQL server is "
        "running, and run python setup_database.py before starting the app."
    )
