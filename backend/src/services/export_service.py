import csv
import io
from collections.abc import Iterable
from datetime import timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from src.models.booking import Booking
from src.models.room import RoomType
from src.models.user import Role
from src.services import booking_list_service, campus_clock
from src.services.booking_list_service import BookingFilters
from src.services.booking_notices import STATUS_LABELS
from src.services.stats_service import Occupation, hours_per_room_week, rate

BOM = "\ufeff"
FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")

ROLE_LABELS = {
    Role.ETUDIANT: "Étudiant",
    Role.ENSEIGNANT: "Enseignant",
    Role.GESTIONNAIRE: "Gestionnaire des salles",
    Role.SCOLARITE: "Agent de scolarité",
    Role.ADMINISTRATEUR: "Administrateur",
}
ROOM_TYPE_LABELS = {
    RoomType.AMPHITHEATRE: "Amphithéâtre",
    RoomType.SALLE_COURS: "Salle de cours",
    RoomType.SALLE_TD: "Salle de TD",
    RoomType.SALLE_TP: "Salle de TP",
    RoomType.SALLE_TRAVAIL: "Salle de travail",
}
BOOKING_HEADERS = (
    "Numéro",
    "Salle",
    "Bâtiment",
    "Date",
    "Début",
    "Fin",
    "Durée (h)",
    "Réservée par",
    "E-mail",
    "Rôle",
    "Motif",
    "Participants",
    "Statut",
    "Présence confirmée",
)


def cell(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, float):
        return format(Decimal(str(value)).normalize(), "f").replace(".", ",")
    text = str(value)
    return f"'{text}" if text.startswith(FORMULA_STARTS) else text


def to_csv(rows: Iterable[Iterable[object]]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
    for row in rows:
        writer.writerow([cell(value) for value in row])
    return (BOM + buffer.getvalue()).encode("utf-8")


def booking_row(booking: Booking) -> tuple[object, ...]:
    start, end = campus_clock.local(booking.start_at), campus_clock.local(booking.end_at)
    return (
        booking.id,
        booking.room.code,
        booking.room.building,
        f"{start:%d/%m/%Y}",
        f"{start:%H:%M}",
        f"{end:%H:%M}",
        round((booking.end_at - booking.start_at).total_seconds() / 3600, 2),
        booking.holder.full_name,
        booking.holder.email,
        ROLE_LABELS[booking.holder.role],
        booking.purpose,
        booking.participants,
        STATUS_LABELS[booking.status],
        "Oui" if booking.checked_in_at else "Non",
    )


def bookings_csv(db: Session, filters: BookingFilters) -> bytes:
    bookings = db.scalars(booking_list_service.ordered(booking_list_service.filtered(filters)))
    return to_csv([BOOKING_HEADERS, *(booking_row(booking) for booking in bookings)])


def percent(value: float) -> float:
    return round(value * 100, 2)


def occupation_csv(result: Occupation) -> bytes:
    per_week, weeks = hours_per_room_week(), len(result.weeks)
    booked = round(sum(item.booked_hours for item in result.rooms), 2)
    available = per_week * weeks * len(result.rooms)
    period_end = result.weeks[-1] + timedelta(days=5)
    no_show = percent(rate(result.no_shows, result.started)) if result.started else "Non disponible"
    rows: list[tuple[object, ...]] = [
        ("Indicateur", "Valeur"),
        ("Période", f"du {result.weeks[0]:%d/%m/%Y} au {period_end:%d/%m/%Y}"),
        ("Bâtiment", result.building or "Tous"),
        ("Heures réservées", booked),
        ("Heures ouvrables", available),
        ("Taux d'occupation (%)", percent(rate(booked, available))),
        ("Taux de non-présentation (%)", no_show),
        (),
        (
            "Salle",
            "Bâtiment",
            "Type",
            "Réservations",
            "Heures réservées",
            "Taux d'occupation (%)",
            *(f"Semaine du {monday:%d/%m/%Y} (%)" for monday in result.weeks),
        ),
    ]
    for item in result.rooms:
        rows.append(
            (
                item.room.code,
                item.room.building,
                ROOM_TYPE_LABELS[item.room.room_type],
                item.bookings,
                item.booked_hours,
                percent(rate(item.booked_hours, per_week * weeks)),
                *(percent(rate(hours, per_week)) for hours in item.weeks),
            )
        )
    return to_csv(rows)
