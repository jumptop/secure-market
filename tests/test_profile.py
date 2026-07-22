# tests/test_profile.py
from conftest import register_and_login, register, login, user_id


def test_bio_xss_escaped(app):
    c = register_and_login(app, "alice")
    c.post("/profile/bio", data={"bio": "<script>alert(1)</script>"})
    html = c.get("/profile").get_data(as_text=True)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html


def test_password_change_requires_current_password(app):
    c = register_and_login(app, "alice")
    # 틀린 현재 비번 → 변경 거부
    c.post("/profile/password",
           data={"current_password": "wrong", "new_password": "newpass456"})
    # 기존 비번으로 여전히 로그인 가능해야 함
    c2 = app.test_client()
    assert login(c2, "alice", "password123").status_code == 302


def test_password_change_success(app):
    c = register_and_login(app, "alice")
    c.post("/profile/password",
           data={"current_password": "password123", "new_password": "newpass456"})
    c2 = app.test_client()
    assert login(c2, "alice", "newpass456").status_code == 302


def test_public_profile_hides_sensitive_fields(app):
    register_and_login(app, "alice")
    viewer = register_and_login(app, "viewer")
    uid = user_id(app, "alice")
    html = viewer.get(f"/user/{uid}").get_data(as_text=True)
    assert "scrypt" not in html  # 해시 미노출
    assert "잔액" not in html      # 잔액 미노출
