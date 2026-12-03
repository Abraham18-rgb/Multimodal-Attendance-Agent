
from database.db import get_db_connection


def mark_attendance(student_code, recognition_distance=None):
    """
    Mark attendance for a recognized student.

    Prevents duplicate attendance on the same date.
    """

    connection = get_db_connection()

    try:
        # Find the student
        student = connection.execute(
            """
            SELECT id, full_name
            FROM students
            WHERE student_code = ?
            """,
            (student_code,)
        ).fetchone()

        # Student does not exist
        if student is None:
            return {
                "success": False,
                "status": "Unknown Student",
                "message": "Student not found."
            }

        # Check today's attendance
        existing = connection.execute(
            """
            SELECT id, check_in_time
            FROM attendance
            WHERE student_id = ?
            AND attendance_date = date('now', 'localtime')
            """,
            (student["id"],)
        ).fetchone()

        # Already marked
        if existing:
            return {
                "success": True,
                "status": "Already Present",
                "student_name": student["full_name"],
                "message": "Attendance already marked today."
            }

        # Insert new attendance
        connection.execute(
            """
            INSERT INTO attendance (
                student_id,
                attendance_date,
                status,
                method,
                confidence
            )
            VALUES (
                ?,
                date('now', 'localtime'),
                'Present',
                'Manual',
                ?
            )
            """,
            (student["id"], recognition_distance)
        )

        connection.commit()

        return {
            "success": True,
            "status": "Marked",
            "student_name": student["full_name"],
            "message": "Attendance marked successfully!"
        }

    except Exception as error:
        connection.rollback()

        return {
            "success": False,
            "status": "Error",
            "message": str(error)
        }

    finally:
        connection.close()
