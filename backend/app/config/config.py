import os
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from dotenv import load_dotenv


load_dotenv()


def _database_url():
    database_url = os.getenv("DATABASE_URL")
    app_env = os.getenv("APP_ENV", "development").lower()

    if not database_url:
        if app_env == "production":
            raise RuntimeError("DATABASE_URL must be set in production")
        return "sqlite:///development.db"

    if database_url.startswith("postgres://"):
        database_url = "postgresql://" + database_url[len("postgres://"):]

    parts = urlsplit(database_url)
    if parts.scheme.startswith("postgresql"):
        query = dict(parse_qsl(parts.query, keep_blank_values=True))
        query.setdefault("sslmode", "require")
        database_url = urlunsplit(
            (parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment)
        )
    return database_url


class Config:
    APP_ENV = os.getenv("APP_ENV", "development").lower()
    SQLALCHEMY_DATABASE_URI = _database_url()
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY") or (
        "local-development-only-change-before-deploy"
        if APP_ENV != "production"
        else None
    )
    JWT_ACCESS_TOKEN_EXPIRES = 60 * 60 * 12
    RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID")
    RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET")
    RAZORPAY_WEBHOOK_SECRET = os.getenv("RAZORPAY_WEBHOOK_SECRET")

    origins = os.getenv("CORS_ORIGINS", "http://localhost:5173")
    CORS_ORIGINS = [origin.strip().rstrip("/") for origin in origins.split(",") if origin.strip()]

    if APP_ENV == "production":
        if not JWT_SECRET_KEY or len(JWT_SECRET_KEY) < 32:
            raise RuntimeError("Set JWT_SECRET_KEY to a randomly generated value of at least 32 characters")
        if not CORS_ORIGINS or "*" in CORS_ORIGINS:
            raise RuntimeError("Set CORS_ORIGINS to the exact deployed frontend origin(s)")
        if not RAZORPAY_KEY_ID or not RAZORPAY_KEY_SECRET or not RAZORPAY_WEBHOOK_SECRET:
            raise RuntimeError("Set the Razorpay key ID, key secret, and webhook secret in production")
