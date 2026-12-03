"""Attendance analytics and cautious teaching-support suggestions."""
from database.db import get_db_connection


def get_attendance_analytics(start_date=None, end_date=None):
    connection = get_db_connection()
    try:
        conditions, params = [], []
        if start_date:
            conditions.append("attendance_date >= ?"); params.append(start_date)
        if end_date:
            conditions.append("attendance_date <= ?"); params.append(end_date)
        where = " WHERE " + " AND ".join(conditions) if conditions else ""
        dates = connection.execute(
            "SELECT DISTINCT attendance_date FROM attendance" + where + " ORDER BY attendance_date",
            params,
        ).fetchall()
        session_dates = [r["attendance_date"] for r in dates]
        students = connection.execute(
            "SELECT id, student_code, full_name, date(created_at) AS registered_on FROM students ORDER BY full_name"
        ).fetchall()
        results = []
        for student in students:
            eligible_dates = [d for d in session_dates if not student["registered_on"] or d >= student["registered_on"]]
            if eligible_dates:
                placeholders = ",".join("?" for _ in eligible_dates)
                count = connection.execute(
                    f"SELECT COUNT(*) FROM attendance WHERE student_id=? AND status='Present' AND attendance_date IN ({placeholders})",
                    [student["id"], *eligible_dates],
                ).fetchone()[0]
            else:
                count = 0
            rate = round((count / len(eligible_dates)) * 100, 2) if eligible_dates else None
            results.append({
                "id": student["id"], "student_code": student["student_code"],
                "full_name": student["full_name"], "sessions_held": len(eligible_dates),
                "present_sessions": count, "attendance_rate": rate,
            })
        return {
            "student_count": len(students), "sessions_counted": len(session_dates),
            "students": results,
            "note": "Attendance rate uses dates with at least one attendance record as class sessions; dates without records are excluded."
        }
    finally:
        connection.close()


def teaching_suggestions(analytics):
    suggestions = []
    for row in analytics.get("students", []):
        rate = row.get("attendance_rate")
        if row.get("sessions_held", 0) >= 3 and rate is not None and rate < 75:
            suggestions.append({
                "student_code": row["student_code"],
                "suggestion": "Consider a supportive check-in with the student and review any barriers to attendance."
            })
    if not suggestions:
        suggestions.append({"suggestion": "Continue reviewing attendance trends and offer support where students request it."})
    return suggestions
