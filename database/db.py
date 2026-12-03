
import sqlite3
from config import Config


def get_db_connection():
    """Create a database connection."""
    connection = sqlite3.connect(Config.DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database():
    """Create tables and safely add new columns to existing databases."""
    Config.DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = get_db_connection()

    try:
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_code TEXT UNIQUE NOT NULL,
                full_name TEXT NOT NULL,
                email TEXT,
                mobile_number TEXT,
                parent_mobile_number TEXT,
                face_encoding TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS attendance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                attendance_date DATE NOT NULL,
                check_in_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                status TEXT DEFAULT 'Present',
                method TEXT DEFAULT 'Face',
                confidence REAL,
                FOREIGN KEY (student_id) REFERENCES students(id),
                UNIQUE(student_id, attendance_date)
            );

            CREATE TABLE IF NOT EXISTS engagement_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER,
                engagement_score REAL,
                detected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (student_id) REFERENCES students(id)
            );

            CREATE TABLE IF NOT EXISTS face_enrollments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL UNIQUE,
                consent_given INTEGER NOT NULL DEFAULT 0,
                sample_path TEXT,
                enrolled_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (student_id) REFERENCES students(id)
            );

            CREATE TABLE IF NOT EXISTS audio_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT,
                confidence REAL,
                detected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS voice_enrollments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL UNIQUE,
                consent_given INTEGER NOT NULL DEFAULT 0,
                sample_path TEXT NOT NULL,
                feature_path TEXT NOT NULL,
                enrolled_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (student_id) REFERENCES students(id)
            );
        """)

        # Safely migrate existing student databases.
        student_columns = {
            row["name"] for row in connection.execute(
                "PRAGMA table_info(students)"
            ).fetchall()
        }

        if "mobile_number" not in student_columns:
            connection.execute(
                "ALTER TABLE students ADD COLUMN mobile_number TEXT"
            )

        if "parent_mobile_number" not in student_columns:
            connection.execute(
                "ALTER TABLE students ADD COLUMN parent_mobile_number TEXT"
            )

        if "parent_sms_consent" not in student_columns:
            connection.execute(
                "ALTER TABLE students ADD COLUMN parent_sms_consent INTEGER NOT NULL DEFAULT 0"
            )

        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_attendance_date ON attendance(attendance_date)"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_engagement_student_date ON engagement_logs(student_id, detected_at)"
        )

        connection.commit()
        print("DATABASE INITIALIZED SUCCESSFULLY!")

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


if __name__ == "__main__":
    initialize_database()
