
import cv2

from modules.vision.recognition import recognize_faces
from modules.vision.attendance import mark_face_attendance
from config import Config


# Consecutive frames required before attendance processing
REQUIRED_FRAMES = 20


def generate_frames():

    camera = cv2.VideoCapture(Config.CAMERA_INDEX)

    if not camera.isOpened():
        print("Camera could not be opened!")
        return

    recognition_counts = {}
    processed_students = set()

    # Store the final result for each recognized student
    student_status = {}

    print("Multimodal Attendance Camera Started!")

    try:

        while True:

            success, frame = camera.read()

            if not success:
                break

            results = recognize_faces(frame)

            detected_students = set()

            for result in results:

                x, y, w, h = result["box"]

                if result["recognized"]:

                    student_code = result["student_code"]
                    full_name = result["full_name"]
                    distance = result["distance"]

                    detected_students.add(student_code)

                    # Already processed during this camera session
                    if student_code in processed_students:

                        label = student_status.get(
                            student_code,
                            f"{full_name} - Already Processed"
                        )

                        color = (0, 255, 0)

                    else:

                        recognition_counts[student_code] = (
                            recognition_counts.get(student_code, 0) + 1
                        )

                        current_count = recognition_counts[student_code]

                        if current_count >= REQUIRED_FRAMES:

                            attendance_result = mark_face_attendance(
                                student_code,
                                distance
                            )

                            if attendance_result["success"]:

                                processed_students.add(student_code)

                                if attendance_result.get("already_marked"):

                                    label = (
                                        f"{full_name} - "
                                        "Already Present"
                                    )

                                else:

                                    label = (
                                        f"{full_name} - "
                                        "Attendance Marked"
                                    )

                                color = (0, 255, 0)

                            else:

                                label = (
                                    f"{full_name} - "
                                    "Attendance Failed"
                                )

                                color = (0, 0, 255)

                                # Keep failed attempts retryable after the face disappears.
                                recognition_counts[student_code] = 0

                            student_status[student_code] = label

                        else:

                            label = (
                                f"{full_name} - Checking "
                                f"{current_count}/{REQUIRED_FRAMES}"
                            )

                            color = (0, 255, 255)

                else:

                    label = "Unknown Face"
                    color = (0, 0, 255)

                # Draw face rectangle
                cv2.rectangle(
                    frame,
                    (x, y),
                    (x + w, y + h),
                    color,
                    2
                )

                # Display recognition status
                cv2.putText(
                    frame,
                    label[:65],
                    (x, max(y - 10, 25)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.55,
                    color,
                    2
                )

            # Reset recognition count when student disappears
            for student_code in list(recognition_counts):

                if student_code not in detected_students:
                    recognition_counts[student_code] = 0

            # Display system information
            cv2.putText(
                frame,
                "MULTIMODAL ATTENDANCE AGENT",
                (15, 30),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (255, 255, 255),
                2
            )

            cv2.putText(
                frame,
                "Face Recognition Active",
                (15, 60),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (0, 255, 0),
                1
            )

            # Convert frame into JPEG
            success, buffer = cv2.imencode(".jpg", frame)

            if not success:
                continue

            frame_bytes = buffer.tobytes()

            # Send frame to Flask
            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n\r\n"
                + frame_bytes
                + b"\r\n"
            )

    finally:

        camera.release()

        print("Camera stopped.")
