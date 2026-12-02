
import base64
import binascii
from pathlib import Path

import cv2
import numpy as np
from flask import Flask, jsonify, request, render_template, Response

from modules.vision.camera import generate_frames
from config import Config, BASE_DIR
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

    student_code = (data.get("student_code") or "").strip()
    full_name = (data.get("full_name") or "").strip()
    email = (data.get("email") or "").strip() or None
    photo_data = data.get("photo")
    consent_given = data.get("consent_given") is True

    if not student_code or not full_name:
        return jsonify({"error": "Student ID and name are required."}), 400

    if not consent_given:
        return jsonify({"error": "Student consent is required before saving a face photo."}), 400

    if not photo_data or not photo_data.startswith("data:image/"):
        return jsonify({"error": "Capture the student's photo before registering."}), 400

    try:
        encoded_photo = photo_data.split(",", 1)[1]
        photo_bytes = base64.b64decode(encoded_photo, validate=True)
    except (IndexError, binascii.Error, ValueError):
        return jsonify({"error": "The captured photo is invalid. Please capture it again."}), 400

    if len(photo_bytes) > 5 * 1024 * 1024:
        return jsonify({"error": "Photo is too large. Please capture a smaller image."}), 413

    image = cv2.imdecode(np.frombuffer(photo_bytes, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        return jsonify({"error": "Could not read the captured photo."}), 400

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    detector = cv2.CascadeClassifier(
        cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    )
    if detector.empty():
        return jsonify({"error": "OpenCV face detector could not be loaded."}), 500

    faces = detector.detectMultiScale(
        gray, scaleFactor=1.1, minNeighbors=5, minSize=(80, 80)
    )

    if len(faces) != 1:
        return jsonify({
            "error": "The photo must contain exactly one clearly visible face. Please retake it."
        }), 400

    x, y, width, height = faces[0]
    face_sample = cv2.resize(gray[y:y + height, x:x + width], (200, 200))

    connection = get_db_connection()
    saved_path = None

    try:
        connection.execute(
            """
            INSERT INTO students (student_code, full_name, email)
            VALUES (?, ?, ?)
            """,
            (student_code, full_name, email)
        )
        student_id = connection.execute(
            "SELECT id FROM students WHERE student_code = ?",
            (student_code,)
        ).fetchone()["id"]

        face_folder = BASE_DIR / "private_data" / "face_samples"
        face_folder.mkdir(parents=True, exist_ok=True)
        saved_path = face_folder / f"student_{student_id}.jpg"

        if not cv2.imwrite(str(saved_path), face_sample):
            raise RuntimeError("Could not save the student's face photo.")

        connection.execute(
            """
            INSERT INTO face_enrollments
            (student_id, consent_given, sample_path)
            VALUES (?, 1, ?)
            """,
            (student_id, str(saved_path))
        )
        connection.commit()

        return jsonify({
            "message": f"{full_name} registered and face photo enrolled successfully.",
            "student_code": student_code,
            "face_enrolled": True
        }), 201

    except Exception as error:
        connection.rollback()
        if saved_path and saved_path.exists():
            saved_path.unlink()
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
