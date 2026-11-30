
import cv2

from modules.vision.recognition import recognize_faces


def main():

    camera = cv2.VideoCapture(0)

    if not camera.isOpened():
        print("Could not open camera!")
        return

    print("\nFACE RECOGNITION ACCURACY TEST")
    print("--------------------------------")
    print("Look at the camera.")
    print("Test your face and consenting participants separately.")
    print("Press Q to exit.")
    print("--------------------------------\n")

    try:
        while True:

            success, frame = camera.read()

            if not success:
                print("Could not read camera frame.")
                break

            results = recognize_faces(frame)

            for result in results:

                x, y, w, h = result["box"]

                distance = result["distance"]
                name = result["full_name"]

                # Print recognition distance
                print(
                    f"Face: {name} | "
                    f"LBPH Distance: {distance}"
                )

                if result["recognized"]:

                    label = f"{name} | Distance: {distance}"
                    color = (0, 255, 0)

                else:

                    label = f"UNKNOWN | Distance: {distance}"
                    color = (0, 0, 255)

                cv2.rectangle(
                    frame,
                    (x, y),
                    (x + w, y + h),
                    color,
                    2
                )

                cv2.putText(
                    frame,
                    label,
                    (x, max(y - 10, 25)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.55,
                    color,
                    2
                )

            cv2.imshow(
                "Face Recognition Accuracy Test",
                frame
            )

            if cv2.waitKey(1) & 0xFF == ord("q"):
                break

    finally:
        camera.release()
        cv2.destroyAllWindows()
        print("\nRecognition test stopped.")


if __name__ == "__main__":
    main()
