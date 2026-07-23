# tests/test_admin.py
from conftest import register_and_login, register, login, user_id, raw_db


def _make_admin(app, username):
    conn = raw_db(app)
    conn.execute("UPDATE user SET is_admin=1 WHERE username=?", (username,))
    conn.commit()


def test_normal_user_admin_access_forbidden(app):
    c = register_and_login(app, "normaluser")
    assert c.get("/admin").status_code == 403


def test_anonymous_admin_redirects_login(client):
    r = client.get("/admin")
    assert r.status_code == 302
    assert "/login" in r.headers["Location"]


def test_register_cannot_set_is_admin(client, app):
    client.post("/register",
                data={"username": "hacker", "password": "password123", "is_admin": "1"})
    is_admin = raw_db(app).execute(
        "SELECT is_admin FROM user WHERE username='hacker'").fetchone()[0]
    assert is_admin == 0


def test_admin_can_access_dashboard(app):
    register_and_login(app, "admin")
    _make_admin(app, "admin")
    c = register_and_login(app, "admin")  # 재로그인으로 권한 반영
    assert c.get("/admin").status_code == 200


def test_admin_changes_user_status_and_logs(app):
    register_and_login(app, "admin")
    _make_admin(app, "admin")
    admin_c = register_and_login(app, "admin")
    register_and_login(app, "victim")
    vid = user_id(app, "victim")

    r = admin_c.post(f"/admin/user/{vid}/status", data={"status": "banned"})
    assert r.status_code == 302
    status = raw_db(app).execute("SELECT status FROM user WHERE id=?", (vid,)).fetchone()[0]
    assert status == "banned"
    actions = [a[0] for a in raw_db(app).execute("SELECT action FROM audit_log").fetchall()]
    assert "admin.set_user_status" in actions


def test_admin_invalid_status_rejected(app):
    register_and_login(app, "admin")
    _make_admin(app, "admin")
    admin_c = register_and_login(app, "admin")
    register_and_login(app, "victim")
    vid = user_id(app, "victim")
    r = admin_c.post(f"/admin/user/{vid}/status", data={"status": "god"})
    assert r.status_code == 400


def test_admin_can_delete_product_and_logs(app):
    seller = register_and_login(app, "seller")
    seller.post("/product/new",
                data={"title": "불량상품", "description": "설명입니다", "price": "1000"})
    pid = raw_db(app).execute("SELECT id FROM product").fetchone()[0]

    register_and_login(app, "admin"); _make_admin(app, "admin")
    admin_c = register_and_login(app, "admin")

    r = admin_c.post(f"/admin/product/{pid}/delete")
    assert r.status_code == 302
    assert raw_db(app).execute("SELECT COUNT(*) FROM product").fetchone()[0] == 0
    actions = [a[0] for a in raw_db(app).execute("SELECT action FROM audit_log").fetchall()]
    assert "admin.delete_product" in actions


def test_normal_user_cannot_delete_via_admin_route(app):
    seller = register_and_login(app, "seller")
    seller.post("/product/new",
                data={"title": "상품", "description": "설명입니다", "price": "1000"})
    pid = raw_db(app).execute("SELECT id FROM product").fetchone()[0]

    attacker = register_and_login(app, "attacker")
    assert attacker.post(f"/admin/product/{pid}/delete").status_code == 403
    assert raw_db(app).execute("SELECT COUNT(*) FROM product").fetchone()[0] == 1
