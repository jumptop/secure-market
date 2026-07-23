# tests/test_wallet.py
import threading

from conftest import register_and_login, user_id, raw_db


def _seed_balance(app, username, amount):
    conn = raw_db(app)
    conn.execute("UPDATE user SET balance=? WHERE username=?", (amount, username))
    conn.commit()


def _transfer(client, to, amount, password="password123"):
    return client.post("/wallet/transfer", data={
        "to_username": to, "amount": str(amount), "password": password})


def test_overdraft_rejected(app):
    alice = register_and_login(app, "alice")
    register_and_login(app, "bob")
    _seed_balance(app, "alice", 100)
    r = _transfer(alice, "bob", 200)
    assert r.status_code == 400
    bal = raw_db(app).execute("SELECT balance FROM user WHERE username='alice'").fetchone()[0]
    assert bal == 100  # 잔액 불변


def test_self_transfer_rejected(app):
    alice = register_and_login(app, "alice")
    _seed_balance(app, "alice", 100)
    assert _transfer(alice, "alice", 10).status_code == 400


def test_wrong_password_rejected(app):
    alice = register_and_login(app, "alice")
    register_and_login(app, "bob")
    _seed_balance(app, "alice", 100)
    r = _transfer(alice, "bob", 10, password="wrongpw")
    assert r.status_code == 403
    bal = raw_db(app).execute("SELECT balance FROM user WHERE username='alice'").fetchone()[0]
    assert bal == 100


def test_normal_transfer(app):
    alice = register_and_login(app, "alice")
    register_and_login(app, "bob")
    _seed_balance(app, "alice", 100)
    _seed_balance(app, "bob", 0)  # 가입 보너스(10000)에 의존하지 않고 시작 잔액을 명시
    assert _transfer(alice, "bob", 30).status_code == 302
    conn = raw_db(app)
    assert conn.execute("SELECT balance FROM user WHERE username='alice'").fetchone()[0] == 70
    assert conn.execute("SELECT balance FROM user WHERE username='bob'").fetchone()[0] == 30


def test_concurrent_transfers_no_balance_duplication(app):
    """핵심: 동시 송금 20건 → 잔액 복제 없음, 원장 무결성 보존."""
    register_and_login(app, "alice")
    register_and_login(app, "bob")
    _seed_balance(app, "alice", 100)  # 10원씩 최대 10건만 성공해야
    _seed_balance(app, "bob", 0)      # 가입 보너스에 의존하지 않도록 bob도 0으로 명시
    alice_id = user_id(app, "alice")

    results = []

    def worker():
        c = app.test_client()
        c.post("/login", data={"username": "alice", "password": "password123"})
        r = c.post("/wallet/transfer",
                   data={"to_username": "bob", "amount": "10", "password": "password123"})
        results.append(r.status_code)

    threads = [threading.Thread(target=worker) for _ in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    conn = raw_db(app)
    alice_bal = conn.execute("SELECT balance FROM user WHERE username='alice'").fetchone()[0]
    bob_bal = conn.execute("SELECT balance FROM user WHERE username='bob'").fetchone()[0]
    ledger = conn.execute("SELECT COALESCE(SUM(amount),0) FROM transfer WHERE from_id=?",
                          (alice_id,)).fetchone()[0]

    assert results.count(302) == 10          # 정확히 10건만 성공
    assert alice_bal == 0 and bob_bal == 100  # 잔액 정확
    assert alice_bal + bob_bal == 100         # 합 보존
    assert ledger == bob_bal                  # 원장 무결성
