import io

import segno

from src.models.room import Room
from src.services.notification_service import app_url


def room_url(room: Room) -> str:
    return app_url(f"/salles/{room.id}")


def room_svg(room: Room) -> str:
    buffer = io.BytesIO()
    segno.make(room_url(room), error="m", micro=False).save(
        buffer, kind="svg", border=4, xmldecl=False, svgclass=None, lineclass=None, omitsize=True, light="#fff"
    )
    return buffer.getvalue().decode()
