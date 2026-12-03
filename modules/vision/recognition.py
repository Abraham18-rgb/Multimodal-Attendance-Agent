
import cv2
import numpy as np
from pathlib import Path
from config import BASE_DIR

from database.db import get_db_connection


FACE_SIZE = (200, 200)
RECOGNITION_THRESHOLD = 70

# Cached recognition model
_cached_recognizer = None
_cached_student_details = {}


face_detector = cv2.CascadeClassifier(
    cv2.data.haarcascades +
    "haarcascade_frontalface_default.xml"
)


def train_face_recognizer():
    """Train LBPH using consented enrolled face samples."""

    connection = get_db_connection()

    try:
        enrollments = connection.execute(
            """
            SELECT
                students.id,
                students.student_code,
                students.full_name,
                face_enrollments.sample_path
            FROM face_enrollments
            JOIN students
                ON students.id = face_enrollments.student_id
            WHERE face_enrollments.consent_given = 1
            AND face_enrollments.sample_path IS NOT NULL
            """
        ).fetchall()

    finally:
        connection.close()

    face_images = []
    student_labels = []
    student_details = {}

    for enrollment in enrollments:

        sample_path = Path(enrollment["sample_path"])
        if not sample_path.is_absolute():
            sample_path = BASE_DIR / sample_path
        image = cv2.imread(str(sample_path), cv2.IMREAD_GRAYSCALE)

        if image is None:
            print(
                "Could not load sample for:",
                enrollment["student_code"]
            )
            continue

        image = cv2.resize(image, FACE_SIZE)

        student_id = enrollment["id"]

        face_images.append(image)
        student_labels.append(student_id)

        student_details[student_id] = {
            "student_code": enrollment["student_code"],
            "full_name": enrollment["full_name"]
        }

    if not face_images:
        return None, {}

    if not hasattr(cv2, "face") or not hasattr(cv2.face, "LBPHFaceRecognizer_create"):
        raise RuntimeError(
            "LBPH face recognition is unavailable. Install opencv-contrib-python."
        )
    recognizer = cv2.face.LBPHFaceRecognizer_create()

    recognizer.train(
        face_images,
        np.array(student_labels, dtype=np.int32)
    )

    return recognizer, student_details


def load_recognition_model(force_reload=False):
    """Load the model once and reuse it."""

    global _cached_recognizer
    global _cached_student_details

    if _cached_recognizer is None or force_reload:

        print("Training face recognition model...")

        recognizer, student_details = train_face_recognizer()

        _cached_recognizer = recognizer
        _cached_student_details = student_details

        if recognizer is not None:
            print("Face recognition model loaded successfully!")
        else:
            print("No enrolled face samples found.")

    return _cached_recognizer, _cached_student_details


def recognize_faces(frame):
    """Recognize faces using the cached LBPH model."""

    recognizer, student_details = load_recognition_model()

    if recognizer is None:
        return []

    gray = cv2.cvtColor(
        frame,
        cv2.COLOR_BGR2GRAY
    )

    faces = face_detector.detectMultiScale(
        gray,
        scaleFactor=1.1,
        minNeighbors=5,
        minSize=(80, 80)
    )

    results = []

    for (x, y, w, h) in faces:

        face = gray[y:y + h, x:x + w]

        face = cv2.resize(
            face,
            FACE_SIZE
        )

        label, distance = recognizer.predict(face)

        student = student_details.get(label)

        if student and distance <= RECOGNITION_THRESHOLD:

            results.append({
                "recognized": True,
                "student_code": student["student_code"],
                "full_name": student["full_name"],
                "distance": round(float(distance), 2),
                "box": (int(x), int(y), int(w), int(h))
            })

        else:

            results.append({
                "recognized": False,
                "student_code": None,
                "full_name": "Unknown",
                "distance": round(float(distance), 2),
                "box": (int(x), int(y), int(w), int(h))
            })

    return results
