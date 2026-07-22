# tests/test_reports.py
from conftest import register_and_login, user_id, raw_db


def _report(client, target_type, target_id, reason="나쁜 행위"):
    return client.post("/report", data={
        "target_type": target_type, "target_id": target_id, "reason": reason})


def _create_product(client):
    client.post("/product/new",
                data={"title": "테스트상품", "description": "설명입니다", "price": "1000"})


def test_self_report_blocked(app):
    c = register_and_login(app, "alice")
    r = _report(c, "user", user_id(app, "alice"))
    assert r.status_code == 400


def test_report_nonexistent_target(app):
    c = register_and_login(app, "alice")
    assert _report(c, "product", "no-such-id").status_code == 404


def test_duplicate_report_blocked(app):
    seller = register_and_login(app, "seller")
    _create_product(seller)
    pid = raw_db(app).execute("SELECT id FROM product").fetchone()[0]
    reporter = register_and_login(app, "reporter")
    _report(reporter, "product", pid)
    assert _report(reporter, "product", pid).status_code == 400


def test_product_auto_blocked_after_3_reports(app):
    seller = register_and_login(app, "seller")
    _create_product(seller)
    pid = raw_db(app).execute("SELECT id FROM product").fetchone()[0]
    for i in range(3):
        _report(register_and_login(app, f"rep{i}"), "product", pid)
    status = raw_db(app).execute("SELECT status FROM product WHERE id=?", (pid,)).fetchone()[0]
    assert status == "blocked"


def test_user_auto_dormant_after_5_reports(app):
    register_and_login(app, "victim")
    vid = user_id(app, "victim")
    for i in range(5):
        _report(register_and_login(app, f"rep{i}"), "user", vid)
    status = raw_db(app).execute("SELECT status FROM user WHERE id=?", (vid,)).fetchone()[0]
    assert status == "dormant"


def test_auto_action_writes_audit_log(app):
    seller = register_and_login(app, "seller")
    _create_product(seller)
    pid = raw_db(app).execute("SELECT id FROM product").fetchone()[0]
    for i in range(3):
        _report(register_and_login(app, f"rep{i}"), "product", pid)
    actions = [r[0] for r in raw_db(app).execute("SELECT action FROM audit_log").fetchall()]
    assert "auto.block_product" in actions
