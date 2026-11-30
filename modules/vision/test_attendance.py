
from database.db import get_db_connection
from modules.vision.attendance import mark_face_attendance


TEST_CODE = "TEST_FACE_001"


def main():

    connection = get_db_connection()

    try:
        # Remove leftover test data from an earlier test
        connection.execute(
            """
            DELETE FROM attendance
            WHERE student_id IN (
                SELECT id FROM students
                WHERE student_code = ?
            )
            """,
            (TEST_CODE,)
        )

        connection.execute(
            """
            DELETE FROM face_enrollments
            WHERE student_id IN (
                SELECT id FROM students
                WHERE student_code = ?
            )
            """,
            (TEST_CODE,)
        )

        connection.execute(
            "DELETE FROM students WHERE student_code = ?",
            (TEST_CODE,)
        )

        # Create a temporary test student
        cursor = connection.execute(
            """
            INSERT INTO students (student_code, full_name)
            VALUES (?, ?)
            """,
            (TEST_CODE, "Temporary Test Student")
        )

        student_id = cursor.lastrowid

        # Create a test consent record
        connection.execute(
            """
            INSERT INTO face_enrollments
            (student_id, consent_given)
            VALUES (?, 1)
            """,
            (student_id,)
        )

        connection.commit()

    finally:
        connection.close()

    try:
        print("\nTEST 1: New attendance")

        first_result = mark_face_attendance(
            TEST_CODE, 30
        )

        print(first_result)

        print("\nTEST 2: Duplicate attendance")

        second_result = mark_face_attendance(
            TEST_CODE, 30
        )

        print(second_result)

    finally:
        # Delete temporary test data
        connection = get_db_connection()

        try:
            connection.execute(
                """
                DELETE FROM attendance
                WHERE student_id = (
                    SELECT id FROM students
                    WHERE student_code = ?
                )
                """,
                (TEST_CODE,)
            )

            connection.execute(
                """
                DELETE FROM face_enrollments
                WHERE student_id = (
                    SELECT id FROM students
                    WHERE student_code = ?
                )
                """,
                (TEST_CODE,)
            )

            connection.execute(
                "DELETE FROM students WHERE student_code = ?",
                (TEST_CODE,)
            )

            connection.commit()
            print("\nTemporary test data cleaned up!")

        finally:
            connection.close()


if __name__ == "__main__":
    main()
