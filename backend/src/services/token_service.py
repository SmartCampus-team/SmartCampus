from datetime import UTC, datetime
from sqlalchemy import delete, select
from sqlalchemy.orm import Session
from src.models.revoked_token import RevokedToken


def revoke(db: Session, jti: str, user_id: int, expires_at: datetime) -> None:
    if db.get(RevokedToken, jti) is None:
        db.add(RevokedToken(jti=jti, user_id=user_id, expires_at=expires_at))
    purge_expired(db)


def is_revoked(db: Session, jti: str) -> bool:
    return db.scalar(select(RevokedToken.jti).where(RevokedToken.jti == jti)) is not None


def purge_expired(db: Session) -> None:
    db.execute(delete(RevokedToken).where(RevokedToken.expires_at < datetime.now(UTC)))
