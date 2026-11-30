
import cv2

from config import BASE_DIR
from database.db import get_db_connection


# Private local folder for face samples
FACE_FOLDER = BASE_DIR / "private_data" / "face_samples"


def enroll_student_face(student_code, consent_given=False):

    if not consent_given:
        return {
            "success": False,
            "message": "Student consent is required."
        }

    connection = get_db_connection()

    try:
        # Find student
        student = connection.execute(
            """
            SELECT id, full_name
            FROM students
            WHERE student_code = ?
            """,
            (student_code,)
        ).fetchone()

        if student is None:
            return {
                "success": False,
                "message": "Student not found."
            }

        # Open webcam
        camera = cv2.VideoCapture(0)

        if not camera.isOpened():
            return {
                "success": False,
                "message": "Could not open camera."
            }

        face_detector = cv2.CascadeClassifier(
            cv2.data.haarcascades +
            "haarcascade_frontalface_default.xml"
        )

        captured_face = None

        print("Look at the camera.")
        print("Press SPACE to capture your face.")
        print("Press Q to cancel.")

        try:
            while True:

                success, frame = camera.read()

                if not success:
                    break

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

                for (x, y, w, h) in faces:
                    cv2.rectangle(
                        frame,
                        (x, y),
                        (x + w, y + h),
                        (0, 255, 0),
                        2
                    )

                cv2.imshow("Student Face Enrollment", frame)

                key = cv2.waitKey(1) & 0xFF

                if key == ord("q"):
                    break

                if key == ord(" ") and len(faces) == 1:

                    x, y, w, h = faces[0]

                    captured_face = gray[
                        y:y + h,
                        x:x + w
                    ].copy()

                    break

        finally:
            camera.release()
            cv2.destroyAllWindows()

        if captured_face is None:
            return {
                "success": False,
                "message": "No face captured. Please try again."
            }

        # Resize face sample
        face_sample = cv2.resize(
            captured_face,
            (200, 200)
        )

        # Create private folder
        FACE_FOLDER.mkdir(
            parents=True,
            exist_ok=True
        )

        # Save face sample
        sample_path = FACE_FOLDER / f"student_{student['id']}.jpg"

        saved = cv2.imwrite(
            str(sample_path),
            face_sample
        )

        if not saved:
            return {
                "success": False,
                "message": "Could not save face sample."
            }

        # Save enrollment details
        connection.execute(
            """
            INSERT INTO face_enrollments
            (student_id, consent_given, sample_path)
            VALUES (?, 1, ?)

            ON CONFLICT(student_id)
            DO UPDATE SET
                consent_given = 1,
                sample_path = excluded.sample_path,
                enrolled_at = CURRENT_TIMESTAMP
            """,
            (student["id"], str(sample_path))
        )

        connection.commit()

        return {
            "success": True,
            "message": f"Face sample saved for {student['full_name']}!"
        }

    finally:
        connection.close()
