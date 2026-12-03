
import os
from pathlib import Path
from dotenv import load_dotenv

# Project root directory
BASE_DIR = Path(__file__).resolve().parent

# Load environment variables
load_dotenv(BASE_DIR / ".env")


class Config:
    # Flask configuration
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key")
    DEBUG = os.getenv("DEBUG", "True").lower() == "true"

    # Database configuration
    DATABASE_PATH = BASE_DIR / "database" / "attendance.db"

    # Upload configuration
    UPLOAD_FOLDER = BASE_DIR / "static" / "uploads"
    MAX_CONTENT_LENGTH = 50 * 1024 * 1024

    # Vision configuration
    CAMERA_INDEX = 0
    FACE_CONFIDENCE_THRESHOLD = 0.6

    # Audio configuration
    AUDIO_SAMPLE_RATE = 44100
    AUDIO_CHANNELS = 1

    # Application configuration
    APP_NAME = "Multimodal Attendance Agent"

    # Optional Twilio SMS configuration. SMS stays disabled until configured.
    TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "")
    TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "")
    TWILIO_FROM_NUMBER = os.getenv("TWILIO_FROM_NUMBER", "")
    SMS_ENABLED = all((TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM_NUMBER))
