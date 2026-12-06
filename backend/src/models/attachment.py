"""Table attachments : pièces justificatives d'une demande (SC-44 : EF-REQ-03, RG-16, ENF-17).

Le contenu est stocké en base, jamais dans un dossier servi par le serveur web : une pièce n'a pas
d'URL publique et n'est servie que par l'API, après contrôle des droits (404 pour un autre étudiant).
"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, LargeBinary, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database import Base
from src.models.user import User


class Attachment(Base):
    __tablename__ = "attachments"
    __table_args__ = (Index("ix_attachments_request", "request_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("admin_requests.id", ondelete="CASCADE"))
    # Nom du fichier chez l'étudiant, sans chemin ; sert seulement à l'affichage et au téléchargement
    filename: Mapped[str] = mapped_column(String(255))
    # Type réel, lu sur les premiers octets du fichier (pas sur l'extension) : PDF, JPEG ou PNG
    content_type: Mapped[str] = mapped_column(String(50))
    size: Mapped[int] = mapped_column(Integer)
    # Chargé seulement au téléchargement, pas pour afficher la liste des pièces
    content: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    uploaded_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    uploaded_by: Mapped[User] = relationship()
