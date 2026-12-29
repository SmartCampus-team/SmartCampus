import threading

import pytest
from sqlalchemy import func, select

from src.database import SessionLocal
from src.models.attachment import Attachment
from src.models.admin_request import RequestType
from src.models.user import Role
from src.services import attachment_service
from src.services.attachment_service import BAD_TYPE, MAX_BYTES, TOO_LARGE, TOO_MANY, clean_filename, real_type
from src.services.common import ServiceError
from src.services.request_service import create_request
from tests.factories import headers_for
from tests.helpers import auth_header, login, reload_user

PDF = b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n1 0 obj\n<<>>\nendobj\n%%EOF\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00" + b"\x00" * 64
EXE = b"MZ\x90\x00\x03\x00\x00\x00" + b"\x00" * 64


@pytest.fixture
def owner(client, make_user):
    make_user(email="yassine@usms.ac.ma")
    return auth_header(login(client, "yassine@usms.ac.ma").json()["access_token"])


@pytest.fixture
def other(client, make_user):
    make_user(email="ines@usms.ac.ma")
    return auth_header(login(client, "ines@usms.ac.ma").json()["access_token"])


@pytest.fixture
def registrar(client, make_user):
    return headers_for(client, make_user, Role.SCOLARITE)


@pytest.fixture
def request_(db, owner):
    return create_request(db, reload_user(db, "yassine@usms.ac.ma"), RequestType.DEMANDE_STAGE, "Convention")


def upload(client, headers, request_id, name="convention.pdf", content=PDF, media="application/pdf"):
    files = {"file": (name, content, media)}
    return client.post(f"/api/requests/{request_id}/attachments", headers=headers, files=files)


def download(client, headers, request_id, attachment_id):
    return client.get(f"/api/requests/{request_id}/attachments/{attachment_id}", headers=headers)


@pytest.mark.parametrize(
    ("name", "content", "media"),
    [("convention.pdf", PDF, "application/pdf"), ("carte.JPG", JPG, "image/jpeg"), ("photo.png", PNG, "image/png")],
)
def test_accepted_formats_appear_on_the_request(client, owner, request_, name, content, media):
    response = upload(client, owner, request_.id, name, content, "application/octet-stream")
    assert response.status_code == 201
    [item] = response.json()["attachments"]
    assert (item["filename"], item["content_type"], item["size"]) == (name, media, len(content))
    assert item["uploaded_by"]["role"] == "etudiant"
    detail = client.get(f"/api/requests/{request_.id}", headers=owner).json()
    assert [a["filename"] for a in detail["attachments"]] == [name]


def test_exactly_5_mb_is_accepted(client, owner, request_):
    content = PDF + b"0" * (MAX_BYTES - len(PDF))
    assert upload(client, owner, request_.id, content=content).status_code == 201


def test_more_than_5_mb_is_refused_with_the_reason(client, owner, request_):
    response = upload(client, owner, request_.id, "gros.pdf", PDF + b"0" * MAX_BYTES)
    assert (response.status_code, response.json()["detail"]) == (413, TOO_LARGE.format(name="gros.pdf"))


@pytest.mark.parametrize("content", [EXE, b"Bonjour, ceci est un texte.", b"GIF89a" + b"\x00" * 10])
def test_real_type_is_checked_not_the_extension(client, owner, request_, content):
    response = upload(client, owner, request_.id, "piece.pdf", content, "application/pdf")
    assert (response.status_code, response.json()["detail"]) == (415, BAD_TYPE.format(name="piece.pdf"))


def test_empty_file(client, owner, request_):
    response = upload(client, owner, request_.id, "vide.pdf", b"")
    assert (response.status_code, response.json()["detail"]) == (422, "« vide.pdf » est vide.")


def test_fourth_attachment_is_refused(client, db, owner, request_):
    for index in range(3):
        assert upload(client, owner, request_.id, f"piece{index}.pdf").status_code == 201
    response = upload(client, owner, request_.id, "piece4.pdf")
    assert (response.status_code, response.json()["detail"]) == (409, TOO_MANY)
    assert db.scalar(select(func.count()).select_from(Attachment)) == 3


def test_simultaneous_uploads_never_exceed_three(db, request_):
    student = reload_user(db, "yassine@usms.ac.ma")
    attachment_service.attach(db, student, request_.id, "a.pdf", PDF)
    attachment_service.attach(db, student, request_.id, "b.pdf", PDF)
    results: list[str] = []

    def send(name: str) -> None:
        with SessionLocal() as session:
            try:
                attachment_service.attach(session, session.merge(student), request_.id, name, PDF)
                results.append("ok")
            except ServiceError as error:
                results.append(str(error.status))

    threads = [threading.Thread(target=send, args=(f"c{index}.pdf",)) for index in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(results) == ["409", "409", "409", "ok"]


def test_download_returns_the_file(client, owner, registrar, request_):
    item = upload(client, owner, request_.id, "Relevé été.pdf").json()["attachments"][0]
    for headers in (owner, registrar):
        response = download(client, headers, request_.id, item["id"])
        assert response.status_code == 200
        assert response.content == PDF
        assert response.headers["content-type"] == "application/pdf"
        assert response.headers["content-disposition"] == (
            "attachment; filename=\"Relev_ _t_.pdf\"; filename*=UTF-8''Relev%C3%A9%20%C3%A9t%C3%A9.pdf"
        )
        assert response.headers["cache-control"] == "private, no-store"
        assert response.headers["x-content-type-options"] == "nosniff"


def test_another_student_gets_404(client, owner, other, request_):
    item = upload(client, owner, request_.id).json()["attachments"][0]
    assert download(client, other, request_.id, item["id"]).status_code == 404
    assert upload(client, other, request_.id).status_code == 404


def test_no_public_url(client, owner, request_):
    item = upload(client, owner, request_.id).json()["attachments"][0]
    assert download(client, {}, request_.id, item["id"]).status_code == 401
    assert "url" not in item


def test_attachment_of_another_request_is_not_served(client, db, owner, request_):
    item = upload(client, owner, request_.id).json()["attachments"][0]
    second = create_request(db, reload_user(db, "yassine@usms.ac.ma"), RequestType.AUTRE, "Autre demande")
    assert download(client, owner, second.id, item["id"]).status_code == 404
    assert download(client, owner, request_.id, 9999).status_code == 404


def test_student_can_attach_while_in_progress(client, owner, registrar, request_):
    client.post(f"/api/requests/{request_.id}/take", headers=registrar)
    response = upload(client, owner, request_.id)
    assert response.status_code == 201
    body = response.json()
    assert (body["status"], [a["filename"] for a in body["attachments"]]) == ("en_cours", ["convention.pdf"])
    detail = client.get(f"/api/requests/{request_.id}", headers=registrar).json()
    assert [a["filename"] for a in detail["attachments"]] == ["convention.pdf"]


@pytest.mark.parametrize(
    ("action", "label"),
    [
        ("ask-info", "Informations complémentaires demandées"),
        ("accept", "Acceptée"),
        ("refuse", "Refusée"),
    ],
)
def test_not_once_answered(client, owner, registrar, request_, action, label):
    client.post(f"/api/requests/{request_.id}/take", headers=registrar)
    answer = client.post(f"/api/requests/{request_.id}/{action}", headers=registrar, json={"comment": "Réponse"})
    assert answer.status_code == 200
    response = upload(client, owner, request_.id)
    assert (response.status_code, response.json()["detail"]) == (
        409,
        f"Vous ne pouvez plus joindre de pièce : la demande est « {label} ».",
    )


def test_registrar_does_not_upload(client, registrar, request_):
    assert upload(client, registrar, request_.id).status_code == 403


def test_missing_file_field(client, owner, request_):
    assert client.post(f"/api/requests/{request_.id}/attachments", headers=owner).status_code == 422


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("../../etc/passwd.pdf", "passwd.pdf"),
        ("C:\\Users\\Asmaa\\carte.png", "carte.png"),
        ("  bulletin\x00.pdf  ", "bulletin.pdf"),
        ("", "piece-jointe"),
        (None, "piece-jointe"),
        ("a" * 300 + ".pdf", "a" * 251 + ".pdf"),
        ("b" * 300, "b" * 255),
    ],
)
def test_clean_filename(raw, expected):
    assert clean_filename(raw) == expected


def test_real_type():
    assert [real_type(item) for item in (PDF, PNG, JPG, EXE)] == ["application/pdf", "image/png", "image/jpeg", None]
