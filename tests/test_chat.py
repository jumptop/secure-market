# tests/test_chat.py
import time

from extensions import socketio
from blueprints.chat import dm_room
from conftest import register_and_login, user_id, raw_db


def test_unauthenticated_socket_rejected(app):
    anon = socketio.test_client(app)
    assert anon.is_connected() is False


def test_authenticated_socket_connects(app):
    c = register_and_login(app, "alice")
    sc = socketio.test_client(app, flask_test_client=c)
    assert sc.is_connected() is True


def test_sender_cannot_be_spoofed(app):
    c = register_and_login(app, "alice")
    sc = socketio.test_client(app, flask_test_client=c)
    sc.emit("join_global")  # 실제 클라이언트처럼 방에 입장(브로드캐스트 수신용)
    sc.get_received()
    # payload에 sender_id를 admin으로 넣어도 서버는 세션(alice)으로 저장/브로드캐스트
    sc.emit("send_message", {"content": "hi", "sender_id": "admin", "username": "admin"})
    recv = [r for r in sc.get_received() if r["name"] == "new_message"]
    assert recv[0]["args"][0]["username"] == "alice"
    # 최종 방어선: DB에 저장된 sender도 세션 사용자여야 한다
    stored = raw_db(app).execute("SELECT sender_id FROM message").fetchone()[0]
    assert stored == user_id(app, "alice")


def test_dm_third_party_cannot_eavesdrop(app):
    alice = register_and_login(app, "alice")
    bob = register_and_login(app, "bob")
    eve = register_and_login(app, "eve")
    room = dm_room(user_id(app, "alice"), user_id(app, "bob"))

    sa = socketio.test_client(app, flask_test_client=alice)
    sb = socketio.test_client(app, flask_test_client=bob)
    se = socketio.test_client(app, flask_test_client=eve)
    for s in (sa, sb, se):
        s.get_received()

    sa.emit("join_dm", {"room": room})
    sb.emit("join_dm", {"room": room})
    se.emit("join_dm", {"room": room})  # 제3자 침입 시도
    sa.emit("send_dm", {"room": room, "content": "비밀"})
    time.sleep(0.1)

    assert len([r for r in sb.get_received() if r["name"] == "new_dm"]) == 1
    assert len([r for r in se.get_received() if r["name"] == "new_dm"]) == 0


def test_dm_third_party_cannot_inject(app):
    alice = register_and_login(app, "alice")
    register_and_login(app, "bob")
    eve = register_and_login(app, "eve")
    room = dm_room(user_id(app, "alice"), user_id(app, "bob"))

    se = socketio.test_client(app, flask_test_client=eve)
    se.emit("send_dm", {"room": room, "content": "침입"})
    time.sleep(0.1)
    eve_id = user_id(app, "eve")
    cnt = raw_db(app).execute(
        "SELECT COUNT(*) FROM message WHERE room=? AND sender_id=?", (room, eve_id)).fetchone()[0]
    assert cnt == 0
