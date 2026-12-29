
import os

class Config:
    BOT_TOKEN = os.getenv("9254642497:AAFT1WWKrUr4QGrMERAfeCSMYJrnna9v32o", "")
    BOT_USERNAME = os.getenv("BOT_USERNAME", "JAN_AI_BOT")

    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
    GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")

    GEMINI_MODEL = os.getenv(
        "GEMINI_MODEL", "gemini-2.5-flash"
    )

    GROQ_MODEL = os.getenv(
        "GROQ_MODEL", "llama-3.3-70b-versatile"
    )

    DATABASE_URL = os.getenv("DATABASE_URL", "")
    WEBHOOK_URL = os.getenv("WEBHOOK_URL", "").rstrip("/")
    WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "")

    ADMIN_IDS = [
        int(x) for x in os.getenv("ADMIN_IDS", "").split(",")
        if x.strip().isdigit()
    ]

    MAX_HISTORY = 16
    MAX_OUTPUT_TOKENS = 4096
