"""Real-time WebSocket server with Socket.IO integration."""

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, Set

import socketio

from backend import models as m
from backend.config import settings
from backend.db import SessionLocal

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

# Admin rooms
admin_sockets: Set[str] = set()


@dataclass
class ConnectionInfo:
    socket_id: str
    user_id: str
    connected_at: datetime
    rooms: Set[str] = field(default_factory=set)


async def get_user_from_token(token: str):
    """Validate JWT token and return user."""
    import jwt

    from backend.config import settings

    try:
        payload = jwt.decode(
            token,
            settings().jwt_secret,
            algorithms=["HS256"],
            issuer="job-agent",
            audience="job-agent-ui",
            options={"require": ["sub", "sid", "exp"]},
        )
        with SessionLocal() as db:
            session = db.get(m.Session, payload["sid"])
            if (
                not session
                or session.revoked
                or session.expires_at <= datetime.utcnow()
                or (session.last_activity_at and session.last_activity_at <= datetime.utcnow() - timedelta(minutes=settings().session_idle_minutes))
                or session.user_id != payload["sub"]
            ):
                return None
            user = db.get(m.User, session.user_id)
            if not user or not user.active:
                return None
            return user
    except Exception:
        return None


@sio.event
async def connect(sid, environ, auth):
    """Handle new socket connection."""
    token = auth.get("token") if auth else None
    if not token:
        logger.warning(f"Socket {sid} connected without token")
        await sio.disconnect(sid)
        return False

    user = await get_user_from_token(token)
    if not user:
        logger.warning(f"Socket {sid} invalid token")
        await sio.disconnect(sid)
        return False

    # Register user
    socket_users[sid] = user.id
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
    if room and room.startswith(("job:", "application:", "thread:")):
        await sio.enter_room(sid, room)
        return {"status": "joined", "room": room}
    return {"status": "denied", "room": room}


@sio.event
async def leave_room(sid, data):
    """Allow clients to leave rooms."""
    room = data.get("room")
    if room:
        await sio.leave_room(sid, room)
        return {"status": "left", "room": room}
    return {"status": "denied"}


async def broadcast_event(event):
    """Broadcast domain event to relevant sockets."""
    try:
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
            await sio.emit("event", event_data, room=room)

    except Exception as e:
        logger.error(f"Error broadcasting event: {e}")


# Admin-only events
@sio.event
async def admin_broadcast(sid, data):
    """Admin broadcast to all users or specific rooms."""
    if sid not in admin_sockets:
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
    if room and room.startswith("thread:"):
        await sio.emit("typing", {"user_id": socket_users.get(sid), "room": room}, room=room, skip_sid=sid)


@sio.event
async def typing_stop(sid, data):
    """Handle typing stop indicator."""
    room = data.get("room")
    if room and room.startswith("thread:"):
        await sio.emit("typing_stop", {"user_id": socket_users.get(sid), "room": room}, room=room, skip_sid=sid)


# Create ASGI app
socket_app = socketio.ASGIApp(sio, socketio_path="/ws/socket.io")


def get_online_users() -> Dict[str, int]:
    """Get count of online users per organization."""
    return {user_id: len(sockets) for user_id, sockets in user_rooms.items()}


def is_user_online(user_id: str) -> bool:
    """Check if user has any active connections."""
    return user_id in user_rooms and len(user_rooms[user_id]) > 0
