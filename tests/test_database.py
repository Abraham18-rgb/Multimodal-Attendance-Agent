import tempfile
import unittest
from pathlib import Path

from config import Config
from database.db import initialize_database, get_db_connection


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_path = Config.DATABASE_PATH
        Config.DATABASE_PATH = Path(self.temp_dir.name) / "attendance_test.db"
        initialize_database()

    def tearDown(self):
        Config.DATABASE_PATH = self.original_path
        self.temp_dir.cleanup()

    def test_schema_has_parent_sms_consent(self):
        connection = get_db_connection()
        try:
            columns = {row["name"] for row in connection.execute("PRAGMA table_info(students)")}
            self.assertIn("parent_mobile_number", columns)
            self.assertIn("parent_sms_consent", columns)
        finally:
            connection.close()

    def test_duplicate_daily_attendance_is_blocked(self):
        connection = get_db_connection()
        try:
            connection.execute("INSERT INTO students(student_code, full_name) VALUES (?, ?)", ("TEST001", "Test Student"))
            student_id = connection.execute("SELECT id FROM students WHERE student_code='TEST001'").fetchone()[0]
            connection.execute("INSERT INTO attendance(student_id, attendance_date, status) VALUES (?, date('now'), 'Present')", (student_id,))
            with self.assertRaises(Exception):
                connection.execute("INSERT INTO attendance(student_id, attendance_date, status) VALUES (?, date('now'), 'Present')", (student_id,))
        finally:
            connection.close()


if __name__ == "__main__":
    unittest.main()
