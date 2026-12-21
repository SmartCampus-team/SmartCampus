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
    title = f"Demande {request.number} : {status_label}"
    body = f"Votre demande « {TYPE_LABELS[request.request_type]} » passe au statut « {status_label} »."
    if comment:
        body += f"\n\nCommentaire de la scolarité :\n{comment}"
    notification_service.notify(db, request.student, "request_status", title, body, detail_link(request))
