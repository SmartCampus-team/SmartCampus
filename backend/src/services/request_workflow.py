"""Cycle de vie d'une demande administrative (SC-38 : EF-REQ-09, RG-13).

Toutes les transitions passent par transition(), qui applique le tableau 13 du cahier des charges :
une transition absente du tableau (par exemple En attente → Acceptée) est refusée avec une erreur 409.
Chaque transition change la date de mise à jour.

    En attente ──prise en charge──▶ En cours de traitement ──acceptation──▶ Acceptée ──clôture──▶ Terminée
                                       │      ▲            └──refus──▶ Refusée
                         compléments   ▼      │  l'étudiant complète
                              Informations complémentaires demandées

La demande est verrouillée pendant la transition (SELECT … FOR UPDATE) : deux agents qui cliquent
en même temps ne peuvent pas la prendre en charge tous les deux.

SC-39 (EF-REQ-13) : chaque transition écrit une ligne d'historique (ancien statut, nouveau statut,
commentaire, auteur, date). Le dépôt écrit la première (request_service.create_request).

SC-40 (EF-REQ-11, RG-15) : la décision (acceptation ou refus) enregistre la réponse, sa date et
l'agent, et écrit une ligne dans AuditLog. Un refus sans motif est bloqué.

SC-41 (EF-REQ-10, RG-15) : la demande de compléments exige un commentaire, visible par l'étudiant
dans l'historique et sur le détail.
"""

from sqlalchemy.orm import Session

from src.models.admin_request import AdminRequest, RequestStatus
from src.models.request_history import RequestHistory
from src.models.user import User
from src.services import audit_service, campus_clock, request_service
from src.services.common import ServiceError

S = RequestStatus

# Tableau 13 : statut actuel → statuts possibles ensuite. Refusée et Terminée sont des statuts finaux.
TRANSITIONS: dict[RequestStatus, frozenset[RequestStatus]] = {
    S.EN_ATTENTE: frozenset({S.EN_COURS}),  # prise en charge (SC-38)
    S.EN_COURS: frozenset({S.ACCEPTEE, S.REFUSEE, S.INFOS_DEMANDEES}),  # décision (SC-40), compléments (SC-41)
    S.INFOS_DEMANDEES: frozenset({S.EN_COURS}),  # l'étudiant complète sa demande (SC-42)
    S.ACCEPTEE: frozenset({S.TERMINEE}),  # clôture une fois le document remis (SC-43)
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


def lock(db: Session, user: User, request_id: int) -> AdminRequest:
    """La demande, verrouillée jusqu'à la fin de la transaction ; 404 comme pour le détail (SC-36)."""
    request = request_service.get_request(db, user, request_id)
    db.refresh(request, with_for_update=True)  # relit le statut à jour sous verrou
    return request


def transition(
    db: Session, request: AdminRequest, target: RequestStatus, actor: User, comment: str | None = None
) -> None:
    """Fait passer la demande au statut `target` si le tableau 13 le permet ; 409 sinon.

    Écrit la ligne d'historique (SC-39). N'enregistre pas : l'appelant complète la demande
    (agent, décision…) puis valide (commit).
    """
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


def take(db: Session, agent: User, request_id: int) -> AdminRequest:
    """Prise en charge (SC-38) : En attente → En cours de traitement ; l'agent devient responsable."""
    request = lock(db, agent, request_id)
    transition(db, request, S.EN_COURS, agent)
    request.agent = agent
    db.commit()
    return request


def clean_comment(comment: str | None) -> str | None:
    """Commentaire sans espaces autour ; None s'il est vide."""
    return (comment or "").strip() or None


def decide(
    db: Session, agent: User, request_id: int, accepted: bool, comment: str | None = None, ip: str | None = None
) -> AdminRequest:
    """Décision (SC-40) : En cours de traitement → Acceptée ou Refusée.

    Le commentaire est la réponse visible par l'étudiant : facultatif pour une acceptation,
    obligatoire pour un refus (RG-15, 422 sinon). Date de décision, agent et AuditLog enregistrés.
    """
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
    """Demande de compléments (SC-41) : En cours de traitement → Informations complémentaires demandées.

    Le commentaire dit à l'étudiant ce qui manque ; il est obligatoire (RG-15, 422 sinon).
    """
    comment = clean_comment(comment)
    if comment is None:
        raise ServiceError(422, INFO_COMMENT_REQUIRED)
    request = lock(db, agent, request_id)
    transition(db, request, S.INFOS_DEMANDEES, agent, comment)
    db.commit()
    return request
