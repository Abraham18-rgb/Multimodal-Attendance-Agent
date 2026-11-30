
import re
from pathlib import Path

import librosa
import numpy as np
import sounddevice as sd
import soundfile as sf

from config import Config
from database.db import get_db_connection


SAMPLE_RATE = Config.AUDIO_SAMPLE_RATE
CHANNELS = Config.AUDIO_CHANNELS
RECORD_SECONDS = 5

BASE_DIR = Path(__file__).resolve().parents[2]
VOICE_FOLDER = BASE_DIR / "private_data" / "voice_samples"


def extract_voice_features(audio):
    """Extract basic MFCC features from recorded audio."""

    mfcc = librosa.feature.mfcc(
        y=audio.astype(np.float32),
        sr=SAMPLE_RATE,
        n_mfcc=13
    )

    mean_features = np.mean(mfcc, axis=1)
    std_features = np.std(mfcc, axis=1)

    features = np.concatenate(
        [mean_features, std_features]
    )

    return features.astype(np.float32)


def enroll_student_voice(student_code):

    student_code = student_code.strip().upper()

    if not student_code:
        return {
            "success": False,
            "message": "Student ID is required."
        }

    if not re.fullmatch(r"[A-Z0-9_-]+", student_code):
        return {
            "success": False,
            "message": "Invalid student ID format."
        }

    connection = get_db_connection()

    try:
        student = connection.execute(
            """
            SELECT id, student_code, full_name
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

        student_id = student["id"]
        student_name = student["full_name"]

        existing = connection.execute(
            """
            SELECT id
            FROM voice_enrollments
            WHERE student_id = ?
            """,
            (student_id,)
        ).fetchone()

        if existing:
            return {
                "success": False,
                "message": "Voice already enrolled for this student."
            }

        print("\nVOICE ENROLLMENT CONSENT")
        print("--------------------------------")
        print(f"Student: {student_name}")
        print(f"Student ID: {student_code}")
        print("\nThis module will:")
        print("- Record your voice for 5 seconds.")
        print("- Save the recording locally.")
        print("- Extract basic voice features.")
        print("- Store enrollment metadata in the database.")
        print("\nVoice recordings are sensitive biometric data.")

        consent = input(
            "\nDo you freely consent to this recording? Type YES: "
        ).strip()

        if consent != "YES":
            return {
                "success": False,
                "message": "Voice enrollment cancelled. No recording made."
            }

        input("\nPress ENTER when you are ready to record...")

        print("\nRecording started. Speak naturally...")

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
                "message": "Recording too quiet. Please try again."
            }

        print("Recording completed!")

        features = extract_voice_features(audio)

        student_folder = VOICE_FOLDER / student_code
        student_folder.mkdir(
            parents=True,
            exist_ok=True
        )

        audio_path = student_folder / "voice_sample.wav"
        feature_path = student_folder / "voice_features.npy"

        try:
            sf.write(
                str(audio_path),
                audio,
                SAMPLE_RATE
            )

            np.save(
                str(feature_path),
                features
            )

            connection.execute(
                """
                INSERT INTO voice_enrollments (
                    student_id,
                    consent_given,
                    sample_path,
                    feature_path
                )
                VALUES (?, ?, ?, ?)
                """,
                (
                    student_id,
                    1,
                    str(audio_path.relative_to(BASE_DIR)),
                    str(feature_path.relative_to(BASE_DIR))
                )
            )

            connection.commit()

        except Exception:
            if audio_path.exists():
                audio_path.unlink()

            if feature_path.exists():
                feature_path.unlink()

            raise

        return {
            "success": True,
            "message": f"Voice enrollment completed for {student_name}!"
        }

    except Exception as error:
        connection.rollback()

        return {
            "success": False,
            "message": f"Voice enrollment error: {error}"
        }

    finally:
        connection.close()


if __name__ == "__main__":

    print("\nMULTIMODAL ATTENDANCE AGENT")
    print("VOICE ENROLLMENT SYSTEM")
    print("--------------------------------")

    student_code = input("Enter student ID: ")

    result = enroll_student_voice(student_code)

    print("\nRESULT:")
    print(result)
