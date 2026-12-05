import os
from pydantic import Field
from pydantic_settings import BaseSettings

# Absolute path to the .env next to this file (neuralhire/.env)
_ENV_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")


class Settings(BaseSettings):
    # ── Database ──────────────────────────────────────────────────
    mongodb_url: str = Field(..., description="MongoDB connection URI")
    db_name: str = "neuralhire"

    # ── JWT ───────────────────────────────────────────────────────
    jwt_secret: str = Field(..., description="JWT signing secret")
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440  # 24 hours

    # ── Mail ──────────────────────────────────────────────────────
    mail_username: str = ""
    mail_password: str = ""
    mail_from: str = "noreply@neuralhire.com"
    mail_server: str = "smtp.gmail.com"
    mail_port: int = 587
    mail_tls: bool = True

    @property
    def mail_password_clean(self) -> str:
        """Gmail App Passwords are shown as 'xxxx xxxx xxxx xxxx' with spaces.
        Strip spaces before passing to SMTP — Gmail requires no spaces."""
        return self.mail_password.replace(" ", "")

    # ── App ───────────────────────────────────────────────────────
    base_url: str = "http://localhost:8000"
    cv_upload_dir: str = "uploads/cvs"

    # ── Qdrant / RAG ──────────────────────────────────────────────
    qdrant_url: str = Field(..., description="Qdrant cluster URL")
    qdrant_api_key: str = ""
    qdrant_collection: str = Field(..., description="Qdrant collection name")
    qdrant_vector_size: int = 1536
    qdrant_distance: str = "Cosine"
    embedding_model_name: str = "text-embedding-3-small"
    openai_api_key: str = ""
    interview_agent_model: str = "gpt-4o-mini"
    stt_model: str = "scribe_v1"
    tts_model: str = "eleven_multilingual_v2"
    elevenlabs_api_key: str = ""
    elevenlabs_voice_id: str = "EXAVITQu4vr4xnSDxMaL"

    # ── Platform admin (NeuralHire operators, not company users) ──
    admin_email: str = "admin@neuralhire.com"
    admin_password: str = "AdminPass123"

    # ── Stripe billing ────────────────────────────────────────────
    stripe_secret_key: str = ""
    stripe_publishable_key: str = ""

    class Config:
        env_file = _ENV_FILE          # ← absolute path, always finds neuralhire/.env
        env_file_encoding = "utf-8"
        extra = "ignore"


settings = Settings()

# Startup diagnostic — printed once when the module loads
if settings.mail_username:
    print(f"  ✓ Mail configured → {settings.mail_username} "
          f"(pwd len={len(settings.mail_password_clean)})")
else:
    print("  ⚠ Mail not configured — emails will print to console (set MAIL_USERNAME/MAIL_PASSWORD in .env)")
