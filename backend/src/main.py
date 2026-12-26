from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from src.api.routes import (
    audit,
    blockings,
    bookings,
    equipment,
    exports,
    incidents,
    login,
    me,
    notifications,
    passwords,
    planning,
    requests,
    rooms,
    sessions,
    settings,
    stats,
    users,
    waitlist,
)
from src.services.common import AuthError

app = FastAPI(title="SmartCampus API")
ROUTERS = (
    login.router,
    sessions.router,
    passwords.router,
    users.router,
    rooms.router,
    equipment.router,
    blockings.router,
    planning.router,
    bookings.router,
    requests.router,
    me.router,
    notifications.router,
    incidents.router,
    settings.router,
    audit.router,
    stats.router,
    waitlist.router,
    exports.router,
)
for router in ROUTERS:
    app.include_router(router)


@app.exception_handler(AuthError)
async def auth_error(request: Request, error: AuthError):
    return JSONResponse(status_code=error.status, content={"detail": error.message})


@app.get("/health")
def health():
    return {"status": "ok"}
