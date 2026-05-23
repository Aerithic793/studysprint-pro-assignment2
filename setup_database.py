from mysql.connector import Error

from config import get_app_settings, get_db_settings
from database import ensure_database_setup, format_database_error, seed_sample_data


def main() -> None:
    settings = get_db_settings(include_database=False)
    app_settings = get_app_settings()

    print("Preparing database connection...")
    print(
        f"Host={settings['host']} Port={settings['port']} User={settings['user']} Database={app_settings['db_name']}"
    )

    ensure_database_setup()
    inserted = seed_sample_data()

    print("Database setup complete.")
    print(
        "Inserted "
        f"{inserted['users']} user(s), "
        f"{inserted['flashcards']} flashcard(s), and "
        f"{inserted['history']} history row(s)."
    )
    print("Demo admin: admin@studysprint.local / admin12345")
    print("Demo student: student@studysprint.local / student12345")


if __name__ == "__main__":
    try:
        main()
    except Error as exc:
        print(format_database_error(exc))
