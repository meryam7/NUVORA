import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

def flag(name, default="false"):
    return os.getenv(name, default).strip().lower() in ("1", "true", "yes", "on")

DATABASE_URL = os.getenv("DATABASE_URL") or "postgresql://postgres:postgres@localhost:54329/nuvora"
DATABASE_CA_FILE = os.getenv("DATABASE_CA_FILE", "")
SECRET_KEY = os.getenv("SECRET_KEY", "")
APP_URL = (os.getenv("APP_URL") or os.getenv("RENDER_EXTERNAL_URL") or "http://localhost:5173").rstrip("/")
PORT = int(os.getenv("PORT", "5000"))
COOKIE_SECURE = flag("COOKIE_SECURE", "true" if APP_URL.startswith("https") else "false")
TRUST_PROXY = flag("TRUST_PROXY")
# Header in which the host's own edge puts the visitor's address. Only set it when that edge always overwrites it.
CLIENT_IP_HEADER = os.getenv("CLIENT_IP_HEADER", "")
RESEND_API_KEY = os.getenv("RESEND_API_KEY", "").strip()
BREVO_API_KEY = os.getenv("BREVO_API_KEY", "").strip()   # used instead of Resend when set
EMAIL_ENABLED = flag("EMAIL_ENABLED")
EMAIL_FROM = os.getenv("EMAIL_FROM", "NUVORA <onboarding@resend.dev>")
MAX_UPLOAD = 8 * 1024 * 1024
