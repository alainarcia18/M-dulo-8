import os
from urllib.parse import quote
from dotenv import load_dotenv

load_dotenv()


def _as_bool(value: str, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in ("true", "1", "yes", "on")


def _build_default_broker_url() -> str:
    """Construye la URL del broker KeyDB/Redis a partir de las variables de entorno."""
    explicit_broker = os.getenv("CELERY_BROKER_URL", "").strip()
    if explicit_broker:
        return explicit_broker

    keydb_url = os.getenv("KEYDB_URL", "").strip()
    if keydb_url:
        return keydb_url

    host = os.getenv("KEYDB_HOST", "127.0.0.1").strip()
    port = os.getenv("KEYDB_PORT", "6379").strip()
    db = os.getenv("KEYDB_DB", "0").strip()
    password = os.getenv("KEYDB_PASSWORD", "").strip()

    if password:
        return f"redis://default:{quote(password, safe='')}@{host}:{port}/{db}"
    return f"redis://{host}:{port}/{db}"


class Config:
    """Configuración centralizada de Flask, KeyDB, Flask-Mail y Celery."""

    # Flask
    SECRET_KEY = os.getenv("SECRET_KEY", "cambia-esta-clave-secreta-en-produccion")
    FLASK_DEBUG = _as_bool(os.getenv("FLASK_DEBUG"), default=True)
    FLASK_HOST = os.getenv("FLASK_HOST", "127.0.0.1")
    FLASK_PORT = int(os.getenv("FLASK_PORT", "5000"))

    # KeyDB / Redis
    KEYDB_URL = os.getenv("KEYDB_URL", "").strip()
    KEYDB_HOST = os.getenv("KEYDB_HOST", "127.0.0.1").strip()
    KEYDB_PORT = int(os.getenv("KEYDB_PORT", "6379"))
    KEYDB_DB = int(os.getenv("KEYDB_DB", "0"))
    KEYDB_PASSWORD = os.getenv("KEYDB_PASSWORD", "").strip() or None
    KEYDB_PREFIX = os.getenv("KEYDB_PREFIX", "libro").strip() or "libro"
    KEYDB_TIMEOUT = int(os.getenv("KEYDB_TIMEOUT", "5"))

    # Flask-Mail (SMTP)
    MAIL_SERVER = os.getenv("MAIL_SERVER", "").strip()
    MAIL_PORT = int(os.getenv("MAIL_PORT", "587"))
    MAIL_USERNAME = os.getenv("MAIL_USERNAME", "").strip()
    MAIL_PASSWORD = os.getenv("MAIL_PASSWORD", "").strip()
    MAIL_USE_TLS = _as_bool(os.getenv("MAIL_USE_TLS"), default=True)
    MAIL_USE_SSL = _as_bool(os.getenv("MAIL_USE_SSL"), default=False)
    MAIL_DEFAULT_SENDER = (
        os.getenv("MAIL_DEFAULT_SENDER", "").strip()
        or os.getenv("MAIL_USERNAME", "").strip()
        or "biblioteca@localhost"
    )
    MAIL_TIMEOUT = int(os.getenv("MAIL_TIMEOUT", "15"))

    # Destinatario que recibe las notificaciones de agregar/eliminar
    NOTIFICATION_EMAIL = (
        os.getenv("NOTIFICATION_EMAIL", "").strip()
        or os.getenv("MAIL_USERNAME", "").strip()
    )

    # Celery con KeyDB como broker de mensajes
    CELERY_BROKER_URL = _build_default_broker_url()
    CELERY_RESULT_BACKEND = (
        os.getenv("CELERY_RESULT_BACKEND", "").strip() or CELERY_BROKER_URL
    )
    CELERY = {
        "broker_url": CELERY_BROKER_URL,
        "result_backend": CELERY_RESULT_BACKEND,
        "task_ignore_result": False,
        "broker_connection_retry_on_startup": True,
        "task_serializer": "json",
        "result_serializer": "json",
        "accept_content": ["json"],
        "timezone": "America/Panama",
        "enable_utc": True,
    }

    ESTADOS_LECTURA = ("Pendiente", "Leyendo", "Leído")
