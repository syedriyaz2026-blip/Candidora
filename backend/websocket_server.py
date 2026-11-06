"""Real-time WebSocket server with Socket.IO integration."""

import hashlib
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, Set

import socketio
from sqlalchemy import or_, select

from backend import models as m
from backend.config import settings
from backend.db import SessionLocal
from backend.rbac import can_access_agency, can_access_organization, user_has_permission, user_has_role

logger = logging.getLogger(__name__)

# Socket.IO server with Redis message queue for scaling
sio = socketio.AsyncServer(
    async_mode="asgi",
    cors_allowed_origins=[settings().frontend_origin],
    logger=False,
    engineio_logger=False,
)

# Room management: user_id -> set of socket_ids
user_rooms: Dict[str, Set[str]] = {}
# Socket mapping: socket_id -> user_id
socket_users: Dict[str, str] = {}
# Socket mapping: socket_id -> session_id. Sessions are revalidated after connect.
socket_sessions: Dict[str, str] = {}
# Dynamic record rooms joined through the authorized join_room event.
socket_dynamic_rooms: Dict[str, Set[str]] = {}

# Admin rooms
admin_sockets: Set[str] = set()


@dataclass
class ConnectionInfo:
    socket_id: str
    user_id: str
    connected_at: datetime
    rooms: Set[str] = field(default_factory=set)


async def get_socket_identity(token: str):
    """Consume a one-time WebSocket ticket and return its active user/session."""
    import jwt

    from backend.config import settings

    try:
        payload = jwt.decode(
            token,
            settings().jwt_secret,
            algorithms=["HS256"],
            issuer="job-agent",
            audience="job-agent-websocket",
            options={"require": ["sub", "sid", "purpose", "exp", "nonce"]},
        )
        if payload.get("purpose") != "websocket_connect":
            return None
        with SessionLocal() as db:
            session = db.get(m.Session, payload["sid"])
            if (
                not session
                or session.revoked
                or session.expires_at <= m.utcnow()
                or (
                    session.last_activity_at
                    and session.last_activity_at <= m.utcnow() - timedelta(minutes=settings().session_idle_minutes)
                )
                or session.user_id != payload["sub"]
            ):
                return None
            user = db.get(m.User, session.user_id)
            if not user or not user.active:
                return None
            nonce_key = "ws_ticket_" + hashlib.sha256(payload["nonce"].encode()).hexdigest()
            ticket_record = db.scalar(
                select(m.SystemSetting)
                .where(
                    m.SystemSetting.user_id == user.id,
                    m.SystemSetting.key == nonce_key,
                )
                .with_for_update()
            )
            if (
                not ticket_record
                or ticket_record.value.get("session_id") != session.id
                or float(ticket_record.value.get("expires_at", 0)) <= time.time()
            ):
                return None
            db.delete(ticket_record)
            db.commit()
            return user, session.id
    except Exception:
        return None


async def get_user_from_token(token: str):
    """Compatibility wrapper returning the user after consuming a ticket."""
    identity = await get_socket_identity(token)
    return identity[0] if identity else None


def active_socket_user(sid: str, require_admin: bool = False):
    """Revalidate account, session and optional privilege for an existing socket."""
    user_id = socket_users.get(sid)
    session_id = socket_sessions.get(sid)
    if not user_id or not session_id:
        return None
    with SessionLocal() as db:
        user = db.get(m.User, user_id)
        session = db.get(m.Session, session_id)
        if (
            not user
            or not user.active
            or not session
            or session.user_id != user_id
            or session.revoked
            or session.expires_at <= m.utcnow()
            or (
                session.last_activity_at
                and session.last_activity_at <= m.utcnow() - timedelta(minutes=settings().session_idle_minutes)
            )
        ):
            return None
        if require_admin and not (user_has_role(db, user_id, "admin") or user_has_role(db, user_id, "super_admin")):
            return None
        return user


async def prune_inactive_sockets():
    """Disconnect sockets whose session or account was revoked after handshake."""
    for sid in list(socket_users):
        if not active_socket_user(sid):
            await sio.disconnect(sid)
        elif sid in admin_sockets and not active_socket_user(sid, require_admin=True):
            admin_sockets.discard(sid)
            await sio.leave_room(sid, "admin")


async def prune_dynamic_room(room: str):
    """Remove sockets that lost record access after joining a dynamic room."""
    if not room.startswith(("job:", "application:", "thread:")):
        return
    participant_sids = {
        participant[0] if isinstance(participant, tuple) else participant
        for participant in list(sio.manager.get_participants("/", room))
    }
    participant_sids.update(sid for sid, rooms in socket_dynamic_rooms.items() if room in rooms)
    for sid in participant_sids:
        user_id = socket_users.get(sid)
        if not user_id or not can_join_room(user_id, room):
            await sio.leave_room(sid, room, namespace="/")
            socket_dynamic_rooms.setdefault(sid, set()).discard(room)


def can_join_room(user_id: str, room: str) -> bool:
    """Authorize dynamic rooms against their underlying tenant-scoped record."""
    if not room or len(room) > 200 or ":" not in room:
        return False
    room_type, object_id = room.split(":", 1)
    if room_type not in {"job", "application", "thread"} or not object_id:
        return False

    with SessionLocal() as db:
        user = db.get(m.User, user_id)
        if not user or not user.active:
            return False
        if user_has_role(db, user_id, "super_admin"):
            return True

        if room_type == "thread":
            return (
                db.scalar(
                    select(m.InternalMessage.id).where(
                        m.InternalMessage.thread_id == object_id,
                        or_(m.InternalMessage.sender_id == user_id, m.InternalMessage.recipient_id == user_id),
                    )
                )
                is not None
            )

        application = db.get(m.Application, object_id) if room_type == "application" else None
        job = db.get(m.Job, application.job_id) if application else db.get(m.Job, object_id)
        if not job:
            return False
        if job.user_id == user_id or (application and application.user_id == user_id):
            return True
        permission = "applications.read" if room_type == "application" else "jobs.read"
        if (
            job.organization_id
            and can_access_organization(db, user_id, job.organization_id)
            and user_has_permission(db, user_id, permission)
        ):
            return True
        if (
            job.agency_id
            and can_access_agency(db, user_id, job.agency_id)
            and user_has_permission(db, user_id, permission)
        ):
            return True
        return (
            room_type == "job"
            and db.scalar(
                select(m.Application.id).where(m.Application.user_id == user_id, m.Application.job_id == job.id)
            )
            is not None
        )


@sio.event
async def connect(sid, environ, auth):
    """Handle new socket connection."""
    token = auth.get("token") if auth else None
    if not token:
        logger.warning(f"Socket {sid} connected without token")
        return False

    identity = await get_socket_identity(token)
    if not identity:
        logger.warning(f"Socket {sid} invalid token")
        return False
    user, session_id = identity

    # Register user
    socket_users[sid] = user.id
    socket_sessions[sid] = session_id
    socket_dynamic_rooms[sid] = set()
    if user.id not in user_rooms:
        user_rooms[user.id] = set()
    user_rooms[user.id].add(sid)

    # Join user's personal room
    await sio.enter_room(sid, f"user:{user.id}")

    # Join role-based rooms
    if user.primary_role_id:
        role = None
        with SessionLocal() as db:
            role = db.get(m.SystemRole, user.primary_role_id)
        if role:
            await sio.enter_room(sid, f"role:{role.name}")

    # Admin check
    if user.primary_role_id:
        # Check if role is admin/super_admin
        with SessionLocal() as db:
            role = db.get(m.SystemRole, user.primary_role_id)
            if role and role.name in ["admin", "super_admin"]:
                admin_sockets.add(sid)
                await sio.enter_room(sid, "admin")

    # Organization room
    if user.organization_id:
        await sio.enter_room(sid, f"org:{user.organization_id}")

    # Agency room
    with SessionLocal() as db:
        membership = db.query(m.AgencyMember).filter(m.AgencyMember.user_id == user.id, m.AgencyMember.active).first()
        if membership:
            await sio.enter_room(sid, f"agency:{membership.agency_id}")

    logger.info(f"User {user.id} connected via socket {sid}")

    # Send initial state
    await sio.emit(
        "connected",
        {
            "user_id": user.id,
            "socket_id": sid,
            "timestamp": datetime.utcnow().isoformat(),
        },
        room=sid,
    )

    return True


@sio.event
async def disconnect(sid):
    """Handle socket disconnection."""
    user_id = socket_users.pop(sid, None)
    socket_sessions.pop(sid, None)
    socket_dynamic_rooms.pop(sid, None)
    if user_id and user_id in user_rooms:
        user_rooms[user_id].discard(sid)
        if not user_rooms[user_id]:
            del user_rooms[user_id]

    admin_sockets.discard(sid)
    logger.info(f"Socket {sid} disconnected")


@sio.event
async def join_room(sid, data):
    """Allow clients to join specific rooms."""
    room = data.get("room")
    user = active_socket_user(sid)
    if not user:
        await sio.disconnect(sid)
        return {"status": "unauthorized"}
    if isinstance(room, str) and can_join_room(user.id, room):
        await sio.enter_room(sid, room)
        socket_dynamic_rooms.setdefault(sid, set()).add(room)
        return {"status": "joined", "room": room}
    return {"status": "denied", "room": room}


@sio.event
async def leave_room(sid, data):
    """Allow clients to leave rooms."""
    room = data.get("room")
    if active_socket_user(sid) and room:
        await sio.leave_room(sid, room)
        socket_dynamic_rooms.setdefault(sid, set()).discard(room)
        return {"status": "left", "room": room}
    return {"status": "denied"}


async def broadcast_event(event):
    """Broadcast domain event to relevant sockets."""
    try:
        await prune_inactive_sockets()
        event_data = {
            "event_type": event.event_type,
            "aggregate_id": event.aggregate_id,
            "aggregate_type": event.aggregate_type,
            "payload": event.payload,
            "timestamp": event.timestamp.isoformat() if hasattr(event.timestamp, "isoformat") else str(event.timestamp),
            "version": event.version,
        }

        # Determine target rooms based on event type
        rooms = set()

        if event.aggregate_type == "Job":
            rooms.add(f"job:{event.aggregate_id}")
        elif event.aggregate_type == "Application":
            rooms.add(f"application:{event.aggregate_id}")
            # Also notify the applicant
            with SessionLocal() as db:
                app = db.get(m.Application, event.aggregate_id)
                if app:
                    rooms.add(f"user:{app.user_id}")
        elif event.aggregate_type == "Notification":
            rooms.add(f"user:{event.payload.get('user_id')}")
        elif event.aggregate_type == "Job":
            # For job events, notify relevant users
            if event.event_type in ["job.published", "job.expired"]:
                # Could add logic to notify matching candidates
                pass
        elif event.event_type.startswith("system.") or event.event_type.startswith("alert."):
            rooms.add("admin")

        # Also send to aggregate-specific room if exists
        rooms.add(f"{event.aggregate_type.lower()}:{event.aggregate_id}")

        # Broadcast to all relevant rooms
        for room in rooms:
            await prune_dynamic_room(room)
            await sio.emit("event", event_data, room=room)

    except Exception as e:
        logger.error(f"Error broadcasting event: {e}")


# Admin-only events
@sio.event
async def admin_broadcast(sid, data):
    """Admin broadcast to all users or specific rooms."""
    if sid not in admin_sockets or not active_socket_user(sid, require_admin=True):
        admin_sockets.discard(sid)
        return {"status": "unauthorized"}

    room = data.get("room", "all")
    event_type = data.get("event_type", "admin.message")

    if room == "all":
        await sio.emit(event_type, data, skip_sid=sid)
    else:
        await sio.emit(event_type, data, room=room)

    return {"status": "broadcasted"}


# Typing indicators
@sio.event
async def typing_start(sid, data):
    """Handle typing indicator."""
    room = data.get("room")
    user = active_socket_user(sid)
    if user and isinstance(room, str) and room.startswith("thread:") and can_join_room(user.id, room):
        await sio.emit("typing", {"user_id": user.id, "room": room}, room=room, skip_sid=sid)


@sio.event
async def typing_stop(sid, data):
    """Handle typing stop indicator."""
    room = data.get("room")
    user = active_socket_user(sid)
    if user and isinstance(room, str) and room.startswith("thread:") and can_join_room(user.id, room):
        await sio.emit("typing_stop", {"user_id": user.id, "room": room}, room=room, skip_sid=sid)


# Create ASGI app
# Current Starlette preserves the mounted path in ``scope['path']``.
socket_app = socketio.ASGIApp(sio, socketio_path="ws/socket.io")


def get_online_users() -> Dict[str, int]:
    """Get count of online users per organization."""
    return {user_id: len(sockets) for user_id, sockets in user_rooms.items()}


def is_user_online(user_id: str) -> bool:
    """Check if user has any active connections."""
    return user_id in user_rooms and len(user_rooms[user_id]) > 0
