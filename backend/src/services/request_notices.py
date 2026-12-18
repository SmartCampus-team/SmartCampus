"""Messages des demandes administratives (SC-49 : EF-NOTIF-07, RG-15).

L'étudiant reçoit une confirmation au dépôt, avec le numéro de sa demande, puis un message à chaque
changement de statut décidé par la scolarité, avec le nouveau statut et le commentaire de l'agent.
Par e-mail et dans l'application (notification_service, SC-46) ; le lien ouvre le détail de la demande.
"""

from sqlalchemy.orm import Session

from src.models.admin_request import AdminRequest, RequestType
from src.services import notification_service

TYPE_LABELS = {
    RequestType.ATTESTATION_SCOLARITE: "Attestation de scolarité",
    RequestType.RELEVE_NOTES: "Relevé de notes",
    RequestType.CERTIFICAT_REUSSITE: "Certificat de réussite",
    RequestType.DEMANDE_STAGE: "Demande de stage",
    RequestType.RECLAMATION: "Réclamation administrative",
    RequestType.AUTRE: "Autre demande",
}


def detail_link(request: AdminRequest) -> str:
    return f"/demandes/{request.id}"


def deposited(db: Session, request: AdminRequest) -> None:
    title = f"Demande {request.number} déposée"
    body = (
        f"Votre demande « {TYPE_LABELS[request.request_type]} » est enregistrée sous le numéro {request.number}.\n"
        "Statut : En attente. Ce numéro identifie votre demande auprès de la scolarité."
    )
    notification_service.notify(db, request.student, "request_deposited", title, body, detail_link(request))


def status_changed(db: Session, request: AdminRequest, status_label: str, comment: str | None) -> None:
    """status_label : le libellé du nouveau statut (request_workflow.LABELS)."""
    title = f"Demande {request.number} : {status_label}"
    body = f"Votre demande « {TYPE_LABELS[request.request_type]} » passe au statut « {status_label} »."
    if comment:
        body += f"\n\nCommentaire de la scolarité :\n{comment}"
    notification_service.notify(db, request.student, "request_status", title, body, detail_link(request))
