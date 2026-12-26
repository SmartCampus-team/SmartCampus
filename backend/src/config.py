from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "postgresql+psycopg://smartcampus:smartcampus@localhost:5432/smartcampus"

    jwt_secret: str = "dev-secret-a-remplacer-en-production-0123456789"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 30

    allowed_email_domain: str = "usms.ac.ma"

    max_failed_attempts: int = 3
    lock_minutes: int = 15

    bcrypt_rounds: int = 12

    seed_password: str = "SmartCampus2026!"

    campus_timezone: str = "Africa/Casablanca"
    opening_hour: int = 8
    closing_hour: int = 20
    slot_minutes: int = 30
    max_booking_minutes_student: int = 120
    max_booking_minutes_teacher: int = 240

    password_reset_minutes: int = 30
    frontend_url: str = "http://localhost:5173"

    mail_backend: str = "console"
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_starttls: bool = False
    mail_from: str = "SmartCampus <no-reply@usms.ac.ma>"

    reminder_minutes: int = 60
    approval_deadline_hours: int = 24

    no_show_limit: int = 3
    no_show_window_days: int = 30
    suspension_days: int = 7


settings = Settings()
