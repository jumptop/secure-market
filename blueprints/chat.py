# blueprints/chat.py
import uuid
import time
from collections import defaultdict, deque
from datetime import datetime, timezone

from flask import Blueprint, render_template, session, g, abort
from flask_socketio import emit, disconnect, join_room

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
    join_room(GLOBAL_ROOM)


# ======================= 1:1 채팅 (DM) =======================
def dm_room(a: str, b: str) -> str:
    """두 사용자 id로 방 이름을 만든다.

    정렬해서 붙이므로 (A,B)와 (B,A)가 같은 방이 된다.
    uuid엔 콜론이 없으므로 ':'로 안전하게 구분된다.
    """
    return ":".join(sorted([a, b]))


def _is_participant(user_id: str, room: str) -> bool:
    """요청자가 이 방의 실제 참여자인지 검증한다.

    이게 이 단계의 핵심 방어. 클라이언트는 임의의 room 문자열을 emit할 수 있으므로,
    'uidX:uidY' 중 하나가 내 id가 아니면 남의 대화방을 엿보려는 시도다 → 차단.
    """
    parts = room.split(":")
    return len(parts) == 2 and user_id in parts


@bp.route("/dm")
@login_required
def dm_list():
    """내가 참여한 1:1 대화 목록.

    room 목록은 message 테이블에서 뽑는다(별도 '대화' 테이블이 없으므로).
    즉 메시지를 한 번도 안 주고받은 상대는 목록에 안 뜬다 — 프로필에서
    '1:1 채팅하기'로 새로 시작하면 첫 메시지 전송 시 여기 나타난다.
    """
    db = get_db()
    # uid는 서버가 만든 uuid라 %, _ 같은 와일드카드 문자가 없어 이스케이프 불필요.
    rows = db.execute(
        "SELECT room, MAX(created_at) AS last_at "
        "FROM message WHERE room != ? AND room LIKE ? "
        "GROUP BY room ORDER BY last_at DESC",
        (GLOBAL_ROOM, f"%{g.user['id']}%"),
    ).fetchall()

    conversations = []
    for row in rows:
        parts = row["room"].split(":")
        # 방 이름에 내 id가 들어있어도 실제 참여자가 아니면(다른 방과 우연히 매칭) 제외.
        if len(parts) != 2 or g.user["id"] not in parts:
            continue
        other_id = parts[0] if parts[1] == g.user["id"] else parts[1]
        other = db.execute(
            "SELECT id, username FROM user WHERE id = ?", (other_id,)
        ).fetchone()
        if other:
            conversations.append({"other": other, "last_at": row["last_at"]})

    return render_template("dm_list.html", conversations=conversations)


@bp.route("/dm/<other_id>")
@login_required
def dm_page(other_id):
    # 자기 자신과의 DM은 막는다.
    if other_id == g.user["id"]:
        abort(400)

    db = get_db()
    other = db.execute(
        "SELECT id, username FROM user WHERE id = ?", (other_id,)
    ).fetchone()
    if other is None:
        abort(404)

    room = dm_room(g.user["id"], other_id)
    rows = db.execute(
        "SELECT m.content, m.created_at, u.username "
        "FROM message m JOIN user u ON u.id = m.sender_id "
        "WHERE m.room = ? ORDER BY m.created_at DESC LIMIT 50",
        (room,),
    ).fetchall()
    messages = list(reversed(rows))
    return render_template("dm.html", other=other, room=room, messages=messages)


@socketio.on("join_dm")
def on_join_dm(data):
    user_id = session.get("user_id")
    room = (data or {}).get("room", "")
    # 참여자가 아니면 방에 넣지 않는다(엿듣기 차단).
    if user_id is None or not _is_participant(user_id, room):
        return
    join_room(room)


@socketio.on("send_dm")
def on_send_dm(data):
    user_id = session.get("user_id")
    if user_id is None:
        disconnect()
        return

    room = (data or {}).get("room", "")
    content = (data or {}).get("content", "")

    # 방 참여자 검증 — 전송 시에도 매번 확인한다(join만 믿지 않는다).
    if not _is_participant(user_id, room):
        return

    ok, _ = validate_message(content)
    if not ok:
        return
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
        (str(uuid.uuid4()), room, user_id, content, created_at),
    )
    db.commit()

    # room 참여자에게만 전달. broadcast=True(전체)를 쓰지 않는 게 포인트.
    emit(
        "new_dm",
        {"username": sender["username"], "content": content, "created_at": created_at},
        room=room,
    )
