# blueprints/chat.py
import uuid
import time
from collections import defaultdict, deque
from datetime import datetime, timezone

from flask import Blueprint, render_template, session, g
from flask_socketio import emit, disconnect

from db import get_db
from extensions import socketio
from decorators import login_required
from validators import validate_message

bp = Blueprint("chat", __name__)

GLOBAL_ROOM = "global"

# --- 메시지 레이트리밋 (사용자당 초당 5건) ---
# 소켓엔 HTTP의 Flask-Limiter가 적용되지 않으므로 직접 만든다.
# user_id -> 최근 전송 시각들(deque). 1초 창에 5건 초과면 드롭.
_RATE_WINDOW = 1.0
_RATE_MAX = 5
_send_times: dict[str, deque] = defaultdict(deque)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _rate_ok(user_id: str) -> bool:
    now = time.monotonic()
    times = _send_times[user_id]
    while times and now - times[0] > _RATE_WINDOW:
        times.popleft()
    if len(times) >= _RATE_MAX:
        return False
    times.append(now)
    return True


# ------------------- HTTP: 채팅 페이지 -------------------
@bp.route("/chat")
@login_required
def chat_page():
    db = get_db()
    # 최근 50개 히스토리를 시간순으로 로드.
    rows = db.execute(
        "SELECT m.content, m.created_at, u.username "
        "FROM message m JOIN user u ON u.id = m.sender_id "
        "WHERE m.room = ? ORDER BY m.created_at DESC LIMIT 50",
        (GLOBAL_ROOM,),
    ).fetchall()
    messages = list(reversed(rows))  # 오래된 것부터 화면에
    return render_template("chat.html", messages=messages)


# ------------------- SocketIO 이벤트 -------------------
@socketio.on("connect")
def on_connect():
    # 함정 1: @login_required(HTTP 데코레이터)는 소켓에 안 통한다.
    # 세션을 직접 확인하고, 미인증이면 연결 자체를 거부한다.
    if "user_id" not in session:
        return False  # 연결 거부


@socketio.on("send_message")
def on_send_message(data):
    # 소켓 연결 후에도 세션이 유효한지 매 메시지마다 확인.
    user_id = session.get("user_id")
    if user_id is None:
        disconnect()
        return

    # 함정 2: sender는 절대 클라이언트 payload에서 받지 않는다.
    # data에 sender_id가 들어있어도 무시한다. 서버 세션이 유일한 진실.
    content = (data or {}).get("content", "")

    ok, _ = validate_message(content)
    if not ok:
        return  # 조용히 드롭

    if not _rate_ok(user_id):
        emit("rate_warning", {"msg": "메시지를 너무 빠르게 보내고 있습니다."})
        return

    db = get_db()
    sender = db.execute(
        "SELECT username FROM user WHERE id = ?", (user_id,)
    ).fetchone()
    if sender is None:
        disconnect()
        return

    created_at = _now_iso()
    db.execute(
        "INSERT INTO message (id, room, sender_id, content, created_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (str(uuid.uuid4()), GLOBAL_ROOM, user_id, content, created_at),
    )
    db.commit()

    # 함정 3: content는 원문 그대로 전달한다. 이스케이프는 클라이언트가
    # textContent로 그릴 때 처리한다(innerHTML 금지). XSS 방어의 마지막 관문.
    emit(
        "new_message",
        {"username": sender["username"], "content": content, "created_at": created_at},
        room=GLOBAL_ROOM,
        broadcast=True,
    )


@socketio.on("join_global")
def on_join_global():
    # 전체 채팅방 입장. 인증은 connect에서 이미 걸렀다.
    if "user_id" not in session:
        disconnect()
        return
    from flask_socketio import join_room
    join_room(GLOBAL_ROOM)
