"""Tables incidents et incident_comments : pannes signalées dans une salle (SC-55 : EF-INCID-01).

Un étudiant ou un enseignant signale un incident (salle, catégorie, description, photo facultative) ;
il naît « Ouvert ». Le gestionnaire des salles le prend en charge (« En cours »), le commente et le
clôture (« Résolu ») : SC-57. L'auteur suit son signalement et lit les commentaires : SC-56.

La photo est stockée en base comme les pièces de SC-44 : jamais d'URL publique, servie seulement par
l'API à l'auteur et au gestionnaire.
"""

import enum
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Integer, LargeBinary, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database import Base
from src.models.room import Room
from src.models.user import User


class IncidentCategory(enum.StrEnum):
    AUDIOVISUEL = "audiovisuel"  # vidéoprojecteur, écran, son
    INFORMATIQUE = "informatique"  # ordinateurs, réseau, Wi-Fi
    ELECTRICITE = "electricite"  # prises, éclairage
    CLIMATISATION = "climatisation"  # chauffage, climatisation, aération
    MOBILIER = "mobilier"  # tables, chaises, tableau
    PROPRETE = "proprete"
    AUTRE = "autre"


class IncidentStatus(enum.StrEnum):
    OUVERT = "ouvert"
    EN_COURS = "en_cours"
    RESOLU = "resolu"


def _enum(enum_class: type[enum.StrEnum], name: str) -> Enum:
    return Enum(
        enum_class,
        name=name,
        native_enum=False,
        length=30,
        values_callable=lambda items: [item.value for item in items],
    )


class IncidentComment(Base):
    """Commentaire du gestionnaire, visible par l'auteur du signalement (SC-57, SC-56)."""

    __tablename__ = "incident_comments"
    __table_args__ = (Index("ix_incident_comments_incident", "incident_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id", ondelete="CASCADE"))
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    author: Mapped[User] = relationship()


class Incident(Base):
    __tablename__ = "incidents"
    __table_args__ = (
        Index("ix_incidents_status_created", "status", "created_at"),
        Index("ix_incidents_reporter", "reporter_id"),
        Index("ix_incidents_room", "room_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))
    reporter_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    category: Mapped[IncidentCategory] = mapped_column(_enum(IncidentCategory, "incident_category"))
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[IncidentStatus] = mapped_column(
        _enum(IncidentStatus, "incident_status"), default=IncidentStatus.OUVERT
    )
    # Photo facultative (JPG ou PNG, 5 Mo au plus) ; le contenu n'est chargé que pour la servir
    photo_filename: Mapped[str | None] = mapped_column(String(255))
    photo_content_type: Mapped[str | None] = mapped_column(String(50))
    photo_size: Mapped[int | None] = mapped_column(Integer)
    photo: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    # Gestionnaire qui l'a pris en charge, date de prise en charge et de résolution (SC-57)
    assignee_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    taken_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    room: Mapped[Room] = relationship()
    reporter: Mapped[User] = relationship(foreign_keys=[reporter_id])
    assignee: Mapped[User | None] = relationship(foreign_keys=[assignee_id])
    comments: Mapped[list[IncidentComment]] = relationship(
        order_by=lambda: (IncidentComment.created_at, IncidentComment.id), cascade="all, delete-orphan"
    )
