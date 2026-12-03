"""Operational session indicators; these are not psychological engagement measurements."""
from datetime import datetime
from database.db import get_db_connection


def log_session_signal(student_id, score, signal_type="manual"):
    score = float(score)
    if not 0 <= score <= 100:
        raise ValueError("score must be between 0 and 100")
    connection = get_db_connection()
    try:
        exists = connection.execute("SELECT id FROM students WHERE id=?", (student_id,)).fetchone()
        if not exists:
            raise ValueError("Student not found")
        connection.execute(
            "INSERT INTO engagement_logs(student_id, engagement_score) VALUES (?, ?)",
            (student_id, score),
        )
        connection.execute(
            "INSERT INTO audio_events(event_type, confidence) VALUES (?, ?)",
            (f"signal:{signal_type}", score / 100.0),
        )
        connection.commit()
        return {"success": True, "student_id": student_id, "score": score}
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def get_student_session_summary(student_id, start_date=None, end_date=None):
    connection = get_db_connection()
    try:
        clauses = ["student_id = ?"]
        params = [student_id]
        if start_date:
            clauses.append("date(detected_at) >= ?"); params.append(start_date)
        if end_date:
            clauses.append("date(detected_at) <= ?"); params.append(end_date)
        rows = connection.execute(
            "SELECT engagement_score, detected_at FROM engagement_logs WHERE "
            + " AND ".join(clauses) + " ORDER BY detected_at", params
        ).fetchall()
        values = [float(r["engagement_score"]) for r in rows if r["engagement_score"] is not None]
        return {
            "student_id": student_id, "samples": len(values),
            "average_score": round(sum(values) / len(values), 2) if values else None,
            "latest_score": values[-1] if values else None,
            "records": [dict(r) for r in rows],
            "interpretation": "Operational heuristic only; not a measure of attention, emotion, or learning."
        }
    finally:
        connection.close()
