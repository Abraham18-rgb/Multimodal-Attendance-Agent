
from database.db import get_db_connection


# Maximum allowed LBPH distance for this prototype.
# Lower distance means a closer match.
RECOGNITION_THRESHOLD = 70


def mark_face_attendance(student_code, recognition_distance):
    """Mark attendance for an enrolled, consented student."""

    # Reject weak matches
    if recognition_distance > RECOGNITION_THRESHOLD:
        return {
            "success": False,
            "message": "Recognition score is not sufficient."
        }

    connection = get_db_connection()

    try:
        # Find student and verify consent
        student = connection.execute(
            """
            SELECT
                students.id,
                students.student_code,
                students.full_name
            FROM students
            JOIN face_enrollments
                ON students.id = face_enrollments.student_id
            WHERE students.student_code = ?
            AND face_enrollments.consent_given = 1
            """,
            (student_code,)
        ).fetchone()

        if student is None:
            return {
                "success": False,
                "message": "Student not found or face consent not recorded."
            }

        # Check whether attendance already exists today
        existing_record = connection.execute(
            """
            SELECT id
            FROM attendance
            WHERE student_id = ?
            AND attendance_date = date('now', 'localtime')
            """,
            (student["id"],)
        ).fetchone()

        if existing_record:
            return {
                "success": True,
                "already_marked": True,
                "message": (
                    f"Attendance already marked for "
                    f"{student['full_name']} today."
                )
            }

        # Mark attendance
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
                'Face',
                ?
            )
            """,
            (
                student["id"],
                recognition_distance
            )
        )

        connection.commit()

        return {
            "success": True,
            "already_marked": False,
            "student_code": student["student_code"],
            "full_name": student["full_name"],
            "message": (
                f"Attendance marked successfully for "
                f"{student['full_name']}!"
            )
        }

    except Exception as error:
        connection.rollback()

        return {
            "success": False,
            "message": f"Attendance error: {error}"
        }

    finally:
        connection.close()
