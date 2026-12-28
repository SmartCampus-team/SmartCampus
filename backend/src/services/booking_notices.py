from datetime import datetime
from sqlalchemy.orm import Session
from urllib.parse import urlencode
from src.config import settings
from src.models.booking import Booking, BookingStatus
from src.models.room import Room
from src.services import campus_clock, notification_service

DAYS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")

STATUS_LABELS = {
    BookingStatus.EN_ATTENTE: "En attente de validation",
    BookingStatus.CONFIRMEE: "Confirmée",
    BookingStatus.REFUSEE: "Refusée",
    BookingStatus.ANNULEE: "Annulée",
    BookingStatus.NON_HONOREE: "Non honorée",
    BookingStatus.TERMINEE: "Terminée",
}

MY_BOOKINGS = "/reservations"
MY_PAST_BOOKINGS = "/reservations?onglet=passees"
MY_CANCELLED_BOOKINGS = "/reservations?onglet=annulees"


def when(booking: Booking) -> str:
    start, end = campus_clock.local(booking.start_at), campus_clock.local(booking.end_at)
    return f"{DAYS[start.weekday()]} {start:%d/%m/%Y}, {start:%H:%M} – {end:%H:%M}"


def details(booking: Booking) -> str:
    return (
        f"Salle : {booking.room.code} ({booking.room.building})\n"
        f"Date et horaires : {when(booking)}\n"
        f"Motif : {booking.purpose}\n"
        f"Statut : {STATUS_LABELS[booking.status]}"
    )


def created(db: Session, booking: Booking) -> None:
    title = f"Réservation {STATUS_LABELS[booking.status].lower()} : salle {booking.room.code}"
    body = f"Votre réservation est enregistrée.\n\n{details(booking)}"
    if booking.status == BookingStatus.EN_ATTENTE:  # SC-50
        body += f"\nÀ valider par le gestionnaire des salles : {booking.approval_reason}"
    notification_service.notify(db, booking.holder, "booking_created", title, body, MY_BOOKINGS)


def updated(db: Session, booking: Booking, before: str) -> None:
    title = f"Réservation modifiée : salle {booking.room.code}"
    body = f"Votre réservation a été modifiée (avant : {before}).\n\n{details(booking)}"
    notification_service.notify(db, booking.holder, "booking_updated", title, body, MY_BOOKINGS)


def cancelled(db: Session, booking: Booking, by_manager: bool) -> None:
    title = f"Réservation annulée : salle {booking.room.code}"
    who = "Le gestionnaire des salles a annulé" if by_manager else "Vous avez annulé"
    reason = f"\nMotif de l'annulation : {booking.cancel_reason}" if booking.cancel_reason else ""
    body = f"{who} votre réservation ; le créneau est de nouveau libre.\n\n{details(booking)}{reason}"
    notification_service.notify(db, booking.holder, "booking_cancelled", title, body, MY_CANCELLED_BOOKINGS)


def reminder(db: Session, booking: Booking, minutes: int) -> None:
    title = f"Rappel : votre réservation en salle {booking.room.code} commence dans {minutes} min"
    if minutes == 60:
        title = f"Rappel : votre réservation en salle {booking.room.code} commence dans 1 h"
    body = (
        f"Votre réservation commence bientôt.\n\n{details(booking)}\n\n"
        "Dès le début, confirmez votre présence dans « Mes réservations » ou en scannant le QR code de la salle ; "
        "sinon la salle est libérée."
    )
    notification_service.notify(db, booking.holder, "booking_reminder", title, body, MY_BOOKINGS)


def no_show(db: Session, booking: Booking, count: int, suspended_until: datetime | None) -> None:
    title = f"Réservation non honorée : salle {booking.room.code}"
    body = (
        "Votre présence n'a pas été confirmée à temps : la salle est libérée pour les autres.\n\n"
        f"{details(booking)}\n\nNon-présentations sur les {settings.no_show_window_days} derniers jours : {count}."
    )
    if suspended_until is not None:
        title = f"Droit de réserver suspendu jusqu'au {campus_clock.local(suspended_until):%d/%m/%Y}"
        body += (
            f"\nVotre droit de réserver est suspendu jusqu'au "
            f"{campus_clock.local(suspended_until):%d/%m/%Y à %H:%M}. Vos réservations déjà faites restent valables."
        )
    notification_service.notify(db, booking.holder, "booking_no_show", title, body, MY_PAST_BOOKINGS)


def search_link(booking: Booking) -> str:
    start, end = campus_clock.local(booking.start_at), campus_clock.local(booking.end_at)
    query = {"date": f"{start:%Y-%m-%d}", "debut": f"{start:%H:%M}", "fin": f"{end:%H:%M}"}
    query["participants"] = str(booking.participants)
    return f"/salles?{urlencode(query)}"


def cancelled_by_room(db: Session, booking: Booking, cause: str, reason: str) -> None:
    title = f"Réservation annulée : salle {booking.room.code} {cause}"
    body = (
        f"La salle {booking.room.code} a été {cause} par le gestionnaire des salles : votre réservation est annulée.\n"
        f"Motif : {reason}\n\n{details(booking)}\n\n"
        "Le lien ci-dessous ouvre la recherche d'une autre salle libre sur le même créneau."
    )
    notification_service.notify(db, booking.holder, "booking_cancelled_room", title, body, search_link(booking))


def displaced_by_teacher(db: Session, booking: Booking, rooms: list[Room]) -> None:
    title = f"Réservation annulée : salle {booking.room.code} attribuée à un enseignant"
    if rooms:
        lines = "\n".join(f"- {room.code} ({room.building}), {room.capacity} places" for room in rooms)
        advice = (
            f"Salles libres sur le même créneau :\n{lines}\n\n"
            "Le lien ci-dessous ouvre la recherche sur ce créneau : le premier qui réserve obtient la salle."
        )
    else:
        advice = (
            "Aucune autre salle assez grande n'est libre sur ce créneau pour le moment. "
            "Le lien ci-dessous ouvre la recherche : essayez un autre horaire."
        )
    body = (
        f"Un enseignant a réservé la salle {booking.room.code} sur votre créneau. "
        "Les enseignants étant prioritaires, votre réservation est annulée.\n\n"
        f"{details(booking)}\n\n{advice}"
    )
    notification_service.notify(db, booking.holder, "booking_displaced", title, body, search_link(booking))


def decided(db: Session, booking: Booking) -> None:
    approved = booking.status == BookingStatus.CONFIRMEE
    title = f"Demande {'validée' if approved else 'refusée'} : salle {booking.room.code}"
    if approved:
        body = f"Le gestionnaire des salles a validé votre demande.\n\n{details(booking)}"
    else:
        manual = booking.decided_by is not None
        who = "Le gestionnaire des salles a refusé" if manual else "Faute de décision, SmartCampus a refusé"
        reason = f"Motif du refus : {booking.decision_reason}"
        body = f"{who} votre demande ; le créneau est libéré.\n{reason}\n\n{details(booking)}"
    link = MY_BOOKINGS if approved else MY_CANCELLED_BOOKINGS
    notification_service.notify(db, booking.holder, "booking_decision", title, body, link)


def series_days(bookings: list[Booking]) -> str:
    days = [f"{campus_clock.local(booking.start_at):%d/%m/%Y}" for booking in bookings]
    return days[0] if len(days) == 1 else f"{', '.join(days[:-1])} et {days[-1]}"


def series_created(db: Session, bookings: list[Booking], skipped: int) -> None:
    first = bookings[0]
    title = f"Série hebdomadaire enregistrée : salle {first.room.code}, {len(bookings)} séances"
    start, end = campus_clock.local(first.start_at), campus_clock.local(first.end_at)
    body = (
        f"Chaque {DAYS[start.weekday()]}, {start:%H:%M} – {end:%H:%M}, salle {first.room.code} "
        f"({first.room.building}).\nSéances : {series_days(bookings)}.\nMotif : {first.purpose}\n"
        f"Statut : {STATUS_LABELS[first.status]}"
    )
    if skipped:
        body += f"\n{skipped} séance(s) en conflit n'ont pas été réservées."
    notification_service.notify(db, first.holder, "booking_series_created", title, body, MY_BOOKINGS)


def series_cancelled(db: Session, bookings: list[Booking]) -> None:
    first = bookings[0]
    title = f"Série annulée : salle {first.room.code}, {len(bookings)} séances"
    body = f"Vous avez annulé les séances à venir de la série : {series_days(bookings)}. Les créneaux sont libres."
    notification_service.notify(db, first.holder, "booking_series_cancelled", title, body, MY_CANCELLED_BOOKINGS)
