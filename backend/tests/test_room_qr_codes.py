from xml.etree import ElementTree

import pytest
import segno

from src.config import settings
from src.models.room import RoomStatus
from src.models.user import Role
from src.services import qr_service
from tests.factories import headers_for, make_room

URL = "/api/rooms/qr-codes"


def test_manager_gets_one_qr_code_per_room(client, db, make_user):
    a101 = make_room(db, code="A-101")
    a103 = make_room(db, code="A-103", status=RoomStatus.HORS_SERVICE)
    make_room(db, code="D-001", status=RoomStatus.ARCHIVEE)
    codes = client.get(URL, headers=headers_for(client, make_user, Role.GESTIONNAIRE)).json()
    assert [(item["code"], item["url"]) for item in codes] == [
        ("A-101", f"{settings.frontend_url}/#/salles/{a101.id}"),
        ("A-103", f"{settings.frontend_url}/#/salles/{a103.id}"),
    ]
    assert ElementTree.fromstring(codes[0]["svg"]).tag.endswith("svg")
    assert codes[0]["svg"] != codes[1]["svg"]


def test_qr_code_only_contains_the_url_of_the_room(db, monkeypatch):
    monkeypatch.setattr("src.services.notification_service.settings.frontend_url", "https://smartcampus.usms.ac.ma/")
    encoded = []
    original = segno.make

    def spy(content, **options):
        encoded.append(content)
        return original(content, **options)

    monkeypatch.setattr(segno, "make", spy)
    room = make_room(db)
    qr_service.room_svg(room)
    assert encoded == [f"https://smartcampus.usms.ac.ma/#/salles/{room.id}"]


@pytest.mark.parametrize("role", [Role.ETUDIANT, Role.ENSEIGNANT, Role.SCOLARITE, Role.ADMINISTRATEUR])
def test_other_roles_get_403(client, make_user, role):
    assert client.get(URL, headers=headers_for(client, make_user, role)).status_code == 403
