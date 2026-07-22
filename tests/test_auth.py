# tests/test_auth.py
from conftest import register, login, register_and_login, get_csrf_token, raw_db


def test_register_and_login(client):
    assert register(client, "alice").status_code == 302
    assert login(client, "alice").status_code == 302


def test_password_is_hashed_not_plaintext(client, app):
    register(client, "alice", "password123")
    row = raw_db(app).execute("SELECT password_hash FROM user WHERE username='alice'").fetchone()
    assert "password123" not in row[0]
    assert row[0].startswith("scrypt:")


def test_sql_injection_in_username_fails_login(client):
    register(client, "alice")
    r = login(client, "' OR 1=1 --", "x")
    assert r.status_code == 401  # 로그인 실패


def test_case_insensitive_login(client):
    register(client, "alice")
    assert login(client, "ALICE").status_code == 302


def test_duplicate_username_case_insensitive_blocked(client):
    register(client, "alice")
    r = register(client, "ALICE")
    assert r.status_code == 400


def test_login_lockout_after_5_failures(app):
    c = app.test_client()
    register(c, "bob")
    for _ in range(5):
        login(c, "bob", "wrongpassword")
    # 5회 실패 후 올바른 비번도 잠금으로 거부
    r = login(c, "bob", "password123")
    assert r.status_code == 403


def test_login_required_redirects(client):
    # 미로그인으로 보호 라우트 접근 → 로그인으로 리다이렉트
    r = client.get("/product/new")
    assert r.status_code == 302
    assert "/login" in r.headers["Location"]


def test_logout_requires_post(app):
    c = register_and_login(app, "alice")
    # GET 로그아웃은 허용되지 않는다(405)
    assert c.get("/logout").status_code == 405


def test_csrf_token_required_on_post(csrf_app):
    # CSRF 토큰 없이 POST → 400
    c = csrf_app.test_client()
    r = c.post("/register", data={"username": "alice", "password": "password123"})
    assert r.status_code == 400
