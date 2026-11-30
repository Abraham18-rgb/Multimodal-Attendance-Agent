
from pathlib import Path

import librosa
import numpy as np
import sounddevice as sd

from config import Config
from database.db import get_db_connection


SAMPLE_RATE = Config.AUDIO_SAMPLE_RATE
CHANNELS = Config.AUDIO_CHANNELS
RECORD_SECONDS = 5

BASE_DIR = Path(__file__).resolve().parents[2]
VOICE_FOLDER = BASE_DIR / "private_data" / "voice_samples"

# Experimental threshold, not a validated identity threshold.
MATCH_THRESHOLD = 0.75


def extract_voice_features(audio):
    """Extract basic MFCC features."""

    mfcc = librosa.feature.mfcc(
        y=audio.astype(np.float32),
        sr=SAMPLE_RATE,
        n_mfcc=13
    )

    mean_features = np.mean(mfcc, axis=1)
    std_features = np.std(mfcc, axis=1)

    return np.concatenate(
        [mean_features, std_features]
    ).astype(np.float32)


def compare_voice_features(enrolled, current):
    """Calculate cosine similarity between two feature vectors."""

    enrolled_norm = np.linalg.norm(enrolled)
    current_norm = np.linalg.norm(current)

    if enrolled_norm == 0 or current_norm == 0:
        return 0.0

    similarity = np.dot(enrolled, current) / (
        enrolled_norm * current_norm
    )

    return float(np.clip(similarity, -1.0, 1.0))


def verify_student_voice(student_code):

    student_code = student_code.strip().upper()

    connection = get_db_connection()

    try:
        student = connection.execute(
            """
            SELECT
                s.id,
                s.full_name,
                v.consent_given,
                v.feature_path
            FROM students s
            JOIN voice_enrollments v
                ON s.id = v.student_id
            WHERE s.student_code = ?
            """,
            (student_code,)
        ).fetchone()

        if student is None:
            return {
                "success": False,
                "message": "Voice enrollment not found."
            }

        if student["consent_given"] != 1:
            return {
                "success": False,
                "message": "Voice enrollment consent is missing."
            }

        feature_path = BASE_DIR / student["feature_path"]

        if not feature_path.is_file():
            return {
                "success": False,
                "message": "Enrolled voice features not found."
            }

        enrolled_features = np.load(
            feature_path,
            allow_pickle=False
        )

        print(f"\nStudent: {student['full_name']}")
        print("Recording a new voice sample...")
        print("Speak naturally for 5 seconds.")

        audio = sd.rec(
            int(RECORD_SECONDS * SAMPLE_RATE),
            samplerate=SAMPLE_RATE,
            channels=CHANNELS,
            dtype="float32"
        )

        sd.wait()

        audio = audio.flatten()

        if np.max(np.abs(audio)) < 0.005:
            return {
                "success": False,
                "message": "Recording too quiet. Try again."
            }

        current_features = extract_voice_features(audio)

        similarity = compare_voice_features(
            enrolled_features,
            current_features
        )

        match = similarity >= MATCH_THRESHOLD

        return {
            "success": True,
            "student_name": student["full_name"],
            "similarity": round(similarity, 4),
            "experimental_match": match,
            "message": (
                "Experimental voice match."
                if match
                else "Voice did not meet the experimental threshold."
            )
        }

    except Exception as error:
        return {
            "success": False,
            "message": f"Voice verification error: {error}"
        }

    finally:
        connection.close()


if __name__ == "__main__":

    print("\nMULTIMODAL ATTENDANCE AGENT")
    print("VOICE VERIFICATION SYSTEM")
    print("--------------------------------")

    student_code = input("Enter student ID: ")

    result = verify_student_voice(student_code)

    print("\nRESULT:")
    print(result)
