from sqlalchemy.orm import Session
from src.models.admin_request import AdminRequest, RequestStatus
from src.models.request_history import RequestHistory
from src.models.user import User
from src.services import audit_service, campus_clock, request_notices, request_service
from src.services.common import ServiceError

S = RequestStatus

TRANSITIONS: dict[RequestStatus, frozenset[RequestStatus]] = {
    S.EN_ATTENTE: frozenset({S.EN_COURS}),  
    S.EN_COURS: frozenset({S.ACCEPTEE, S.REFUSEE, S.INFOS_DEMANDEES}),  
    S.INFOS_DEMANDEES: frozenset({S.EN_COURS}),  
    S.ACCEPTEE: frozenset({S.TERMINEE}),
    S.REFUSEE: frozenset(),
    S.TERMINEE: frozenset(),
}

LABELS = {
    S.EN_ATTENTE: "En attente",
    S.EN_COURS: "En cours de traitement",
    S.INFOS_DEMANDEES: "Informations complémentaires demandées",
    S.ACCEPTEE: "Acceptée",
    S.REFUSEE: "Refusée",
    S.TERMINEE: "Terminée",
}

FORBIDDEN = "Transition impossible : « {current} » → « {target} »."
ALREADY = "La demande est déjà « {current} »."
REFUSAL_REASON_REQUIRED = "Indiquez le motif du refus : l'étudiant le verra sur sa demande."
INFO_COMMENT_REQUIRED = "Précisez les informations ou la pièce attendues : l'étudiant verra ce commentaire."
COMPLETE_EMPTY = "Ajoutez un message ou une pièce pour compléter votre demande."
NOT_WAITING = "Votre demande n'attend pas de compléments : elle est « {status} »."


def lock(db: Session, user: User, request_id: int) -> AdminRequest:
    request = request_service.get_request(db, user, request_id)
    db.refresh(request, with_for_update=True)  
    return request


def transition(
    db: Session, request: AdminRequest, target: RequestStatus, actor: User, comment: str | None = None
) -> None:

    if target == request.status:
        raise ServiceError(409, ALREADY.format(current=LABELS[target]))
    if target not in TRANSITIONS[request.status]:
        raise ServiceError(409, FORBIDDEN.format(current=LABELS[request.status], target=LABELS[target]))
    line = RequestHistory(request_id=request.id, from_status=request.status, to_status=target, comment=comment)
    line.author_id = actor.id
    line.created_at = campus_clock.now()
    db.add(line)
    request.status = target
    request.updated_at = line.created_at
    if actor.id != request.student_id:
        request_notices.status_changed(db, request, LABELS[target], comment)


def take(db: Session, agent: User, request_id: int) -> AdminRequest:
    request = lock(db, agent, request_id)
    transition(db, request, S.EN_COURS, agent)
    request.agent = agent
    db.commit()
    return request


def clean_comment(comment: str | None) -> str | None:
    return (comment or "").strip() or None


def decide(
    db: Session, agent: User, request_id: int, accepted: bool, comment: str | None = None, ip: str | None = None
) -> AdminRequest:

    comment = clean_comment(comment)
    if not accepted and comment is None:
        raise ServiceError(422, REFUSAL_REASON_REQUIRED)
    request = lock(db, agent, request_id)
    transition(db, request, S.ACCEPTEE if accepted else S.REFUSEE, agent, comment)
    request.response = comment
    request.decided_at = request.updated_at
    request.decided_by = agent
    action = "REQUEST_ACCEPTED" if accepted else "REQUEST_REFUSED"
    audit_service.record(db, action, actor=agent, target=request.number, ip=ip)
    db.commit()
    return request


def ask_info(db: Session, agent: User, request_id: int, comment: str | None) -> AdminRequest:

    comment = clean_comment(comment)
    if comment is None:
        raise ServiceError(422, INFO_COMMENT_REQUIRED)
    request = lock(db, agent, request_id)
    transition(db, request, S.INFOS_DEMANDEES, agent, comment)
    db.commit()
    return request


def complete(
    db: Session,
    student: User,
    request_id: int,
    message: str | None,
    filename: str | None = None,
    content: bytes | None = None,
) -> AdminRequest:

    from src.services import attachment_service  

    message = clean_comment(message)
    if message is None and content is None:
        raise ServiceError(422, COMPLETE_EMPTY)
    request = lock(db, student, request_id)  
    if request.status != S.INFOS_DEMANDEES:
        raise ServiceError(409, NOT_WAITING.format(status=LABELS[request.status]))
    lines = [message] if message else []
    if content is not None:
        attachment = attachment_service.add(db, request, student, filename, content)
        lines.append(f"Pièce jointe : « {attachment.filename} »")
    transition(db, request, S.EN_COURS, student, "\n".join(lines))
    db.commit()
    return request


def close(db: Session, agent: User, request_id: int) -> AdminRequest:
    request = lock(db, agent, request_id)
    transition(db, request, S.TERMINEE, agent)
    db.commit()
    return request
