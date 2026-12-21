import enum
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Sequence, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database import Base
from src.models.user import User

class RequestType(enum.StrEnum):
    ATTESTATION_SCOLARITE = "attestation_scolarite"
    RELEVE_NOTES = "releve_notes"
    CERTIFICAT_REUSSITE = "certificat_reussite"
    DEMANDE_STAGE = "demande_stage"
    RECLAMATION = "reclamation"
    AUTRE = "autre"


class RequestStatus(enum.StrEnum):

    EN_ATTENTE = "en_attente"
    EN_COURS = "en_cours"
    INFOS_DEMANDEES = "infos_demandees"
    ACCEPTEE = "acceptee"
    REFUSEE = "refusee"
    TERMINEE = "terminee"

REQUEST_NUMBER_SEQ = Sequence("request_number_seq", metadata=Base.metadata)

def _enum(enum_class: type[enum.StrEnum], name: str) -> Enum:
    return Enum(
        enum_class,
        name=name,
        native_enum=False,
        length=30,
        values_callable=lambda items: [item.value for item in items],
    )

class AdminRequest(Base):
    __tablename__ = "admin_requests"
    __table_args__ = (
        Index("ix_admin_requests_student", "student_id"),
        Index("ix_admin_requests_status_created", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(20), unique=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    request_type: Mapped[RequestType] = mapped_column(_enum(RequestType, "request_type"))
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[RequestStatus] = mapped_column(
        _enum(RequestStatus, "request_status"), default=RequestStatus.EN_ATTENTE
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    agent_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))

    response: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))

    student: Mapped[User] = relationship(foreign_keys=[student_id])
    agent: Mapped[User | None] = relationship(foreign_keys=[agent_id])
    decided_by: Mapped[User | None] = relationship(foreign_keys=[decided_by_id])
