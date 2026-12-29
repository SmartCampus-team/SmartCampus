import re
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from src.models.admin_request import AdminRequest, RequestStatus
from src.models.attachment import Attachment
from src.models.user import User
from src.services import request_service, request_workflow
from src.services.common import ServiceError

MAX_BYTES = 5 * 1024 * 1024
MAX_PER_REQUEST = 3
# « Informations demandées » passe par « Compléter ma demande », qui relance aussi le traitement.
OPEN_STATUSES = frozenset({RequestStatus.EN_ATTENTE, RequestStatus.EN_COURS})
SIGNATURES = (
    ("application/pdf", b"%PDF-"),
    ("image/png", b"\x89PNG\r\n\x1a\n"),
    ("image/jpeg", b"\xff\xd8\xff"),
)

TOO_MANY = "Une demande compte au plus 3 pièces jointes."
EMPTY = "« {name} » est vide."
TOO_LARGE = "« {name} » dépasse 5 Mo : choisissez un fichier plus léger."
BAD_TYPE = "« {name} » n'est pas un PDF, un JPG ou un PNG : seuls ces formats sont acceptés."
LOCKED = "Vous ne pouvez plus joindre de pièce : la demande est « {status} »."
NOT_FOUND = "Pièce jointe introuvable."
DEFAULT_NAME = "piece-jointe"


def real_type(content: bytes) -> str | None:
    for media_type, signature in SIGNATURES:
        if content.startswith(signature):
            return media_type
    return None

def clean_filename(filename: str | None) -> str:
    name = re.split(r"[\\/]", filename or "")[-1]
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip()
    if len(name) > 255:
        stem, dot, extension = name.rpartition(".")
        name = stem[: 254 - len(extension)] + dot + extension if dot and len(extension) <= 10 else name[:255]
    return name or DEFAULT_NAME


def add(db: Session, request: AdminRequest, user: User, filename: str | None, content: bytes) -> Attachment:
    name = clean_filename(filename)
    count = db.scalar(select(func.count()).select_from(Attachment).where(Attachment.request_id == request.id))
    if count >= MAX_PER_REQUEST:
        raise ServiceError(409, TOO_MANY)
    if not content:
        raise ServiceError(422, EMPTY.format(name=name))
    if len(content) > MAX_BYTES:
        raise ServiceError(413, TOO_LARGE.format(name=name))
    media_type = real_type(content)
    if media_type is None:
        raise ServiceError(415, BAD_TYPE.format(name=name))
    attachment = Attachment(filename=name, content_type=media_type, size=len(content), content=content)
    attachment.request_id = request.id
    attachment.uploaded_by = user
    db.add(attachment)
    db.flush()
    return attachment


def attach(db: Session, student: User, request_id: int, filename: str | None, content: bytes) -> AdminRequest:
    request = request_workflow.lock(db, student, request_id)
    if request.status not in OPEN_STATUSES:
        raise ServiceError(409, LOCKED.format(status=request_workflow.LABELS[request.status]))
    add(db, request, student, filename, content)
    db.commit()
    return request

def list_for(db: Session, request: AdminRequest) -> list[Attachment]:
    query = select(Attachment).where(Attachment.request_id == request.id).order_by(Attachment.id)
    return list(db.scalars(query))

def get_file(db: Session, user: User, request_id: int, attachment_id: int) -> Attachment:
    request = request_service.get_request(db, user, request_id)
    attachment = db.get(Attachment, attachment_id)
    if attachment is None or attachment.request_id != request.id:
        raise ServiceError(404, NOT_FOUND)
    return attachment
