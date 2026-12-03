
import base64
import binascii
import csv
import io
import re
import base64 as _base64
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from flask import (
    Flask, jsonify, request, render_template, Response, send_file
)

from modules.vision.camera import generate_frames
from modules.vision.recognition import load_recognition_model
from config import Config, BASE_DIR
from database.db import initialize_database, get_db_connection
from modules.analytics.analytics_manager import get_attendance_analytics, teaching_suggestions
from modules.engagement.engagement_manager import log_session_signal, get_student_session_summary

app = Flask(__name__)
app.config.from_object(Config)

FACE_FOLDER = BASE_DIR / "private_data" / "face_samples"
MAX_PHOTO_BYTES = 5 * 1024 * 1024


def valid_mobile_number(value):
    cleaned = re.sub(r"[\s-]", "", value or "")
    return bool(re.fullmatch(r"(?:\+91)?[6-9]\d{9}", cleaned))


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/api/health")
def health():
    connection = get_db_connection()
    try:
        connection.execute("SELECT 1").fetchone()
        return jsonify({"status": "healthy", "database": "connected"})
    finally:
        connection.close()


@app.route("/api/students", methods=["GET"])
def get_students():
    connection = get_db_connection()
    try:
        students = connection.execute("""
            SELECT
                id,
                student_code,
                full_name,
                email,
                mobile_number,
                parent_mobile_number
            FROM students
            ORDER BY id DESC
        """).fetchall()

        return jsonify([dict(student) for student in students])
    finally:
        connection.close()


@app.route("/api/students/<int:student_id>", methods=["DELETE"])
def delete_student(student_id):
    connection = get_db_connection()
    sample_path = None

    try:
        student = connection.execute(
            "SELECT id, student_code FROM students WHERE id = ?",
            (student_id,)
        ).fetchone()

        if student is None:
            return jsonify({"error": "Student not found."}), 404

        enrollment = connection.execute(
            "SELECT sample_path FROM face_enrollments WHERE student_id = ?",
            (student_id,)
        ).fetchone()

        if enrollment:
            sample_path = enrollment["sample_path"]

        voice_files = connection.execute(
            "SELECT sample_path, feature_path FROM voice_enrollments WHERE student_id = ?",
            (student_id,)
        ).fetchall()

        connection.execute("BEGIN")

        connection.execute(
            "DELETE FROM attendance WHERE student_id = ?",
            (student_id,)
        )

        table_names = {
            row["name"] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }

        for table in (
            "face_enrollments",
            "voice_enrollments",
            "engagement_logs"
        ):
            if table in table_names:
                columns = {
                    row["name"] for row in connection.execute(
                        f"PRAGMA table_info({table})"
                    ).fetchall()
                }

                if "student_id" in columns:
                    connection.execute(
                        f"DELETE FROM {table} WHERE student_id = ?",
                        (student_id,)
                    )

        connection.execute(
            "DELETE FROM students WHERE id = ?",
            (student_id,)
        )

        connection.commit()

        if sample_path:
            try:
                saved_path = Path(sample_path).resolve()
                face_folder = FACE_FOLDER.resolve()
                if saved_path.is_relative_to(face_folder) and saved_path.is_file():
                    saved_path.unlink()
            except (OSError, ValueError):
                app.logger.exception("Could not remove the student's face photo.")

        voice_folder = (BASE_DIR / "private_data" / "voice_samples").resolve()
        for voice_file in voice_files:
            for path_value in (voice_file["sample_path"], voice_file["feature_path"]):
                if not path_value:
                    continue
                try:
                    candidate = Path(path_value).resolve()
                    if candidate.is_relative_to(voice_folder) and candidate.is_file():
                        candidate.unlink()
                except (OSError, ValueError):
                    app.logger.exception("Could not remove a student's voice file.")

        try:
            load_recognition_model(force_reload=True)
        except Exception:
            app.logger.exception("Face model refresh after deletion failed.")

        return jsonify({
            "message": (
                f"Student {student['student_code']} deleted successfully."
            )
        }), 200

    except Exception as error:
        connection.rollback()
        app.logger.exception("Student deletion failed")
        return jsonify({"error": str(error)}), 400

    finally:
        connection.close()


@app.route("/api/students", methods=["POST"])
def add_student():
    data = request.get_json(silent=True) or {}

    student_code = (data.get("student_code") or "").strip()
    full_name = (data.get("full_name") or "").strip()
    email = (data.get("email") or "").strip() or None
    mobile_number = (data.get("mobile_number") or "").strip()
    parent_mobile_number = (
        data.get("parent_mobile_number") or ""
    ).strip()
    parent_sms_consent = data.get("parent_sms_consent") is True

    photo_data = data.get("face_image")
    consent_given = data.get("consent_given") is True

    if not student_code or not full_name:
        return jsonify({
            "error": "Student ID and full name are required."
        }), 400

    if not mobile_number:
        return jsonify({
            "error": "Student mobile number is required."
        }), 400

    if not valid_mobile_number(mobile_number):
        return jsonify({
            "error": (
                "Enter a valid student mobile number "
                "with 10 digits, optionally with +91."
            )
        }), 400

    if not parent_mobile_number:
        return jsonify({
            "error": "Parent mobile number is required."
        }), 400

    if not valid_mobile_number(parent_mobile_number):
        return jsonify({
            "error": (
                "Enter a valid parent mobile number "
                "with 10 digits, optionally with +91."
            )
        }), 400

    if not photo_data:
        return jsonify({
            "error": "A student face photo is required."
        }), 400

    if not consent_given:
        return jsonify({
            "error": "Student consent is required for face enrollment."
        }), 400

    if (
        not isinstance(photo_data, str)
        or not photo_data.startswith("data:image/jpeg;base64,")
    ):
        return jsonify({
            "error": "Invalid photo format. Please capture the photo again."
        }), 400

    try:
        encoded = photo_data.split(",", 1)[1]
        image_bytes = base64.b64decode(encoded, validate=True)

    except (IndexError, binascii.Error, ValueError):
        return jsonify({
            "error": "The captured photo could not be decoded."
        }), 400

    if not image_bytes or len(image_bytes) > MAX_PHOTO_BYTES:
        return jsonify({
            "error": "Photo must be non-empty and no larger than 5 MB."
        }), 400

    image_array = np.frombuffer(image_bytes, dtype=np.uint8)
    image = cv2.imdecode(image_array, cv2.IMREAD_COLOR)

    if image is None:
        return jsonify({
            "error": "Could not read the captured photo."
        }), 400

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    detector = cv2.CascadeClassifier(
        cv2.data.haarcascades
        + "haarcascade_frontalface_default.xml"
    )

    if detector.empty():
        app.logger.error("OpenCV Haar cascade could not be loaded.")
        return jsonify({
            "error": (
                "Face detector could not be loaded. "
                "Check OpenCV installation."
            )
        }), 500

    faces = detector.detectMultiScale(
        gray,
        scaleFactor=1.1,
        minNeighbors=5,
        minSize=(80, 80)
    )

    if len(faces) != 1:
        return jsonify({
            "error": (
                "Please capture a clear photo "
                "with exactly one face visible."
            )
        }), 400

    x, y, w, h = faces[0]

    face_sample = cv2.resize(
        gray[y:y + h, x:x + w],
        (200, 200)
    )

    connection = get_db_connection()
    sample_path = None
    created_file = False

    try:
        connection.execute("BEGIN")

        connection.execute("""
            INSERT INTO students (
                student_code,
                full_name,
                email,
                mobile_number,
                parent_mobile_number,
                parent_sms_consent
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            student_code,
            full_name,
            email,
            mobile_number,
            parent_mobile_number,
            1 if parent_sms_consent else 0
        ))

        student = connection.execute(
            "SELECT id FROM students WHERE student_code = ?",
            (student_code,)
        ).fetchone()

        if student is None:
            raise RuntimeError(
                "Student record could not be retrieved after registration."
            )

        FACE_FOLDER.mkdir(parents=True, exist_ok=True)

        sample_path = FACE_FOLDER / f"student_{student['id']}.jpg"

        if not cv2.imwrite(str(sample_path), face_sample):
            raise RuntimeError(
                "Could not save the student's face sample."
            )

        created_file = True

        connection.execute("""
            INSERT INTO face_enrollments (
                student_id,
                consent_given,
                sample_path
            )
            VALUES (?, 1, ?)
        """, (
            student["id"],
            str(sample_path)
        ))

        connection.commit()
        try:
            load_recognition_model(force_reload=True)
        except Exception:
            app.logger.exception("Face model refresh after enrollment failed.")

        return jsonify({
            "message": (
                f"{full_name} registered successfully with face enrollment!"
            ),
            "student_code": student_code,
            "mobile_number": mobile_number,
            "parent_mobile_number": parent_mobile_number,
            "face_enrolled": True
        }), 201

    except Exception as error:
        connection.rollback()

        if created_file and sample_path and sample_path.exists():
            try:
                sample_path.unlink()
            except OSError:
                app.logger.exception(
                    "Could not remove uncommitted face sample."
                )

        app.logger.exception("Student registration failed")
        return jsonify({"error": str(error)}), 400

    finally:
        connection.close()


@app.route("/api/students/<int:student_id>/photo", methods=["GET"])
def get_student_photo(student_id):
    connection = get_db_connection()

    try:
        enrollment = connection.execute("""
            SELECT sample_path
            FROM face_enrollments
            WHERE student_id = ?
        """, (student_id,)).fetchone()

        if not enrollment or not enrollment["sample_path"]:
            return jsonify({"error": "Photo not found."}), 404

        photo_path = Path(enrollment["sample_path"]).resolve()
        face_folder = FACE_FOLDER.resolve()

        if (
            not photo_path.is_relative_to(face_folder)
            or not photo_path.is_file()
        ):
            return jsonify({"error": "Photo not found."}), 404

        return send_file(photo_path, mimetype="image/jpeg")

    finally:
        connection.close()


@app.route("/api/attendance", methods=["POST"])
def mark_attendance():
    data = request.get_json(silent=True) or {}
    student_code = (data.get("student_code") or "").strip()

    if not student_code:
        return jsonify({
            "error": "Student ID is required"
        }), 400

    connection = get_db_connection()

    try:
        student = connection.execute(
            "SELECT id FROM students WHERE student_code = ?",
            (student_code,)
        ).fetchone()

        if student is None:
            return jsonify({
                "error": "Student not found"
            }), 404

        existing = connection.execute("""
            SELECT id FROM attendance
            WHERE student_id = ?
            AND attendance_date = date('now', 'localtime')
        """, (student["id"],)).fetchone()
        if existing:
            return jsonify({
                "message": "Attendance is already marked for today.",
                "student_code": student_code,
                "status": "Already Present"
            }), 200

        connection.execute("""
            INSERT INTO attendance (
                student_id,
                attendance_date,
                status,
                method
            )
            VALUES (?, date('now', 'localtime'), 'Present', 'Manual')
        """, (student["id"],))

        connection.commit()

        return jsonify({
            "message": "Attendance marked successfully!",
            "student_code": student_code,
            "status": "Present"
        }), 201

    except Exception as error:
        connection.rollback()
        return jsonify({"error": str(error)}), 400

    finally:
        connection.close()


@app.route("/api/attendance", methods=["GET"])
def get_attendance():
    connection = get_db_connection()

    try:
        records = connection.execute("""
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
        """).fetchall()

        return jsonify([dict(record) for record in records])

    finally:
        connection.close()


@app.route("/api/attendance/overview", methods=["GET"])
def attendance_overview():
    selected_date = (request.args.get("date") or "").strip()

    if not selected_date:
        selected_date = datetime.now().strftime("%Y-%m-%d")

    try:
        datetime.strptime(selected_date, "%Y-%m-%d")
    except ValueError:
        return jsonify({
            "error": "Invalid date. Use YYYY-MM-DD."
        }), 400

    connection = get_db_connection()

    try:
        students = connection.execute("""
            SELECT
                s.id,
                s.student_code,
                s.full_name,
                s.mobile_number,
                s.parent_mobile_number,
                a.status,
                a.method
            FROM students s
            LEFT JOIN attendance a
                ON a.student_id = s.id
                AND a.attendance_date = ?
            ORDER BY s.full_name ASC
        """, (selected_date,)).fetchall()

        present = []
        absent = []

        for student in students:
            item = dict(student)
            item["photo_url"] = (
                f"/api/students/{student['id']}/photo"
            )

            if item["status"] == "Present":
                present.append(item)
            else:
                item["status"] = "Absent"
                absent.append(item)

        return jsonify({
            "date": selected_date,
            "present": present,
            "absent": absent,
            "present_count": len(present),
            "absent_count": len(absent)
        })

    finally:
        connection.close()


def get_attendance_report_rows():
    start_date = (request.args.get("start_date") or "").strip()
    end_date = (request.args.get("end_date") or "").strip()
    search = (request.args.get("search") or "").strip()
    status = (request.args.get("status") or "All").strip()

    for date_value in (start_date, end_date):
        if date_value:
            try:
                datetime.strptime(date_value, "%Y-%m-%d")
            except ValueError:
                raise ValueError("Dates must use YYYY-MM-DD format.")
    if start_date and end_date and start_date > end_date:
        raise ValueError("Start date cannot be after end date.")
    if status not in ("All", "Present", "Absent"):
        raise ValueError("Status must be All, Present, or Absent.")

    date_conditions, date_params = [], []
    if start_date:
        date_conditions.append("attendance_date >= ?"); date_params.append(start_date)
    if end_date:
        date_conditions.append("attendance_date <= ?"); date_params.append(end_date)
    date_where = " WHERE " + " AND ".join(date_conditions) if date_conditions else ""

    conditions, parameters = [], []
    if search:
        conditions.append("(s.student_code LIKE ? OR s.full_name LIKE ?)")
        parameters.extend([f"%{search}%", f"%{search}%"])
    if status == "Present":
        conditions.append("a.id IS NOT NULL")
    elif status == "Absent":
        conditions.append("a.id IS NULL")
    where_sql = " WHERE " + " AND ".join(conditions) if conditions else ""

    query = """
        WITH session_dates AS (
            SELECT DISTINCT attendance_date FROM attendance
    """ + date_where + """
        )
        SELECT s.student_code, s.full_name, d.attendance_date,
               COALESCE(a.status, 'Absent') AS status,
               COALESCE(a.method, 'Not recorded') AS method
        FROM students s
        JOIN session_dates d ON date(s.created_at) <= d.attendance_date
        LEFT JOIN attendance a
          ON a.student_id=s.id AND a.attendance_date=d.attendance_date
    """ + where_sql + """
        ORDER BY d.attendance_date DESC, s.full_name ASC
    """
    connection = get_db_connection()
    try:
        return [dict(row) for row in connection.execute(
            query, [*date_params, *parameters]
        ).fetchall()]
    finally:
        connection.close()


@app.route("/api/reports/attendance", methods=["GET"])
def attendance_report():
    try:
        return jsonify(get_attendance_report_rows())
    except ValueError as error:
        return jsonify({"error": str(error)}), 400


@app.route("/api/reports/attendance/export", methods=["GET"])
def export_attendance_report():
    try:
        rows = get_attendance_report_rows()
        output = io.StringIO()
        writer = csv.writer(output)

        writer.writerow([
            "Student Code",
            "Student Name",
            "Date",
            "Status",
            "Method"
        ])

        for row in rows:
            writer.writerow([
                row["student_code"],
                row["full_name"],
                row["attendance_date"],
                row["status"],
                row["method"]
            ])

        return Response(
            output.getvalue(),
            mimetype="text/csv; charset=utf-8",
            headers={
                "Content-Disposition":
                    "attachment; filename=attendance_report.csv"
            }
        )

    except ValueError as error:
        return jsonify({"error": str(error)}), 400


@app.route("/api/dashboard-stats", methods=["GET"])
def dashboard_stats():
    connection = get_db_connection()

    try:
        total_students = connection.execute(
            "SELECT COUNT(*) FROM students"
        ).fetchone()[0]

        present_today = connection.execute("""
            SELECT COUNT(DISTINCT student_id)
            FROM attendance
            WHERE attendance_date = date('now', 'localtime')
            AND status = 'Present'
        """).fetchone()[0]

        absent_today = total_students - present_today

        attendance_percentage = (
            (present_today / total_students) * 100
            if total_students else 0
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


@app.route("/api/analytics/attendance", methods=["GET"])
def attendance_analytics():
    start_date = (request.args.get("start_date") or "").strip() or None
    end_date = (request.args.get("end_date") or "").strip() or None
    for value in (start_date, end_date):
        if value:
            try:
                datetime.strptime(value, "%Y-%m-%d")
            except ValueError:
                return jsonify({"error": "Dates must use YYYY-MM-DD."}), 400
    result = get_attendance_analytics(start_date, end_date)
    result["teaching_suggestions"] = teaching_suggestions(result)
    return jsonify(result)


@app.route("/api/engagement/<int:student_id>", methods=["GET"])
def engagement_summary(student_id):
    return jsonify(get_student_session_summary(student_id))


@app.route("/api/engagement", methods=["POST"])
def add_engagement_signal():
    data = request.get_json(silent=True) or {}
    try:
        result = log_session_signal(
            int(data.get("student_id")),
            float(data.get("score")),
            str(data.get("signal_type") or "manual")[:40]
        )
        return jsonify(result), 201
    except (TypeError, ValueError) as error:
        return jsonify({"error": str(error)}), 400


@app.route("/api/notifications/absence/<int:student_id>", methods=["POST"])
def notify_parent_absence(student_id):
    """Send a single absence SMS only after explicit API request and consent."""
    if not Config.SMS_ENABLED:
        return jsonify({
            "error": "SMS is not configured. Add Twilio credentials to .env."
        }), 503

    data = request.get_json(silent=True) or {}
    attendance_date = (data.get("date") or datetime.now().strftime("%Y-%m-%d")).strip()
    try:
        datetime.strptime(attendance_date, "%Y-%m-%d")
    except ValueError:
        return jsonify({"error": "Date must use YYYY-MM-DD."}), 400

    connection = get_db_connection()
    try:
        student = connection.execute("""
            SELECT s.student_code, s.full_name, s.parent_mobile_number,
                   s.parent_sms_consent, a.status
            FROM students s
            LEFT JOIN attendance a
              ON a.student_id=s.id AND a.attendance_date=?
            WHERE s.id=?
        """, (attendance_date, student_id)).fetchone()
        if not student:
            return jsonify({"error": "Student not found."}), 404
        if student["status"] == "Present":
            return jsonify({"error": "Student is marked present; no absence SMS sent."}), 409
        if not student["parent_sms_consent"]:
            return jsonify({"error": "Parent SMS consent was not given during registration."}), 403
        phone = re.sub(r"[\s-]", "", student["parent_mobile_number"] or "")
        if re.fullmatch(r"[6-9]\d{9}", phone):
            phone = "+91" + phone
        if not re.fullmatch(r"\+91[6-9]\d{9}", phone):
            return jsonify({"error": "A valid parent mobile number is not available."}), 400

        message = (
            f"Attendance alert: {student['full_name']} ({student['student_code']}) "
            f"has no attendance record for {attendance_date}. "
            "Please contact the institution if this is unexpected."
        )
        account = Config.TWILIO_ACCOUNT_SID
        endpoint = f"https://api.twilio.com/2010-04-01/Accounts/{account}/Messages.json"
        payload = urllib.parse.urlencode({
            "To": phone, "From": Config.TWILIO_FROM_NUMBER, "Body": message
        }).encode()
        auth = _base64.b64encode(
            f"{account}:{Config.TWILIO_AUTH_TOKEN}".encode()
        ).decode()
        req = urllib.request.Request(
            endpoint, data=payload,
            headers={"Authorization": f"Basic {auth}",
                     "Content-Type": "application/x-www-form-urlencoded"}
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as response:
                provider_result = response.read().decode("utf-8", "replace")
            return jsonify({
                "success": True,
                "message": "Absence SMS accepted by Twilio.",
                "provider_response": provider_result
            }), 200
        except Exception as error:
            app.logger.exception("Parent absence SMS failed")
            return jsonify({"error": f"SMS provider error: {error}"}), 502
    finally:
        connection.close()


if __name__ == "__main__":
    initialize_database()
    app.run(debug=app.config["DEBUG"])
