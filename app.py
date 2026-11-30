
from flask import Flask, jsonify, request, render_template, Response
from modules.vision.camera import generate_frames
from config import Config
from database.db import initialize_database, get_db_connection

app = Flask(__name__)
app.config.from_object(Config)


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/api/health")
def health():
    return jsonify({
        "status": "healthy",
        "database": "connected"
    })


@app.route("/api/students", methods=["GET"])
def get_students():
    connection = get_db_connection()

    try:
        students = connection.execute(
            "SELECT id, student_code, full_name, email FROM students"
        ).fetchall()

        return jsonify([dict(student) for student in students])

    finally:
        connection.close()


@app.route("/api/students", methods=["POST"])
def add_student():
    data = request.get_json(silent=True) or {}

    student_code = data.get("student_code")
    full_name = data.get("full_name")
    email = data.get("email")

    if not student_code or not full_name:
        return jsonify({
            "error": "Student ID and name are required"
        }), 400

    connection = get_db_connection()

    try:
        connection.execute(
            """
            INSERT INTO students (student_code, full_name, email)
            VALUES (?, ?, ?)
            """,
            (student_code, full_name, email)
        )
        connection.commit()

        return jsonify({
            "message": "Student registered successfully!"
        }), 201

    except Exception as error:
        return jsonify({"error": str(error)}), 400

    finally:
        connection.close()


@app.route("/api/attendance", methods=["POST"])
def mark_attendance():
    data = request.get_json(silent=True) or {}

    student_code = data.get("student_code")

    if not student_code:
        return jsonify({"error": "Student ID is required"}), 400

    connection = get_db_connection()

    try:
        student = connection.execute(
            "SELECT id FROM students WHERE student_code = ?",
            (student_code,)
        ).fetchone()

        if student is None:
            return jsonify({"error": "Student not found"}), 404

        connection.execute(
            """
            INSERT INTO attendance
            (student_id, attendance_date, status, method)
            VALUES (?, date('now', 'localtime'), 'Present', 'Manual')
            """,
            (student["id"],)
        )

        connection.commit()

        return jsonify({
            "message": "Attendance marked successfully!",
            "student_code": student_code,
            "status": "Present"
        }), 201

    except Exception as error:
        return jsonify({"error": str(error)}), 400

    finally:
        connection.close()


@app.route("/api/attendance", methods=["GET"])
def get_attendance():
    connection = get_db_connection()

    try:
        records = connection.execute(
            """
            SELECT
                attendance.id,
                students.student_code,
                students.full_name,
                attendance.attendance_date,
                attendance.status,
                attendance.method
            FROM attendance
            JOIN students
            ON attendance.student_id = students.id
            ORDER BY attendance.id DESC
            """
        ).fetchall()

        return jsonify([dict(record) for record in records])

    finally:
        connection.close()


@app.route("/api/dashboard-stats")
def dashboard_stats():
    connection = get_db_connection()

    try:
        total_students = connection.execute(
            "SELECT COUNT(*) FROM students"
        ).fetchone()[0]

        present_today = connection.execute(
            """
            SELECT COUNT(DISTINCT student_id)
            FROM attendance
            WHERE attendance_date = date('now', 'localtime')
            AND status = 'Present'
            """
        ).fetchone()[0]

        absent_today = total_students - present_today

        attendance_percentage = (
            (present_today / total_students) * 100
            if total_students > 0 else 0
        )

        return jsonify({
            "total_students": total_students,
            "present_today": present_today,
            "absent_today": absent_today,
            "attendance_percentage": round(
                attendance_percentage, 2
            )
        })

    finally:
        connection.close()

@app.route("/video_feed")
def video_feed():
    return Response(
        generate_frames(),
        mimetype="multipart/x-mixed-replace; boundary=frame"
    )
if __name__ == "__main__":
    initialize_database()
    app.run(debug=app.config["DEBUG"])
