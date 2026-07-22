# tests/test_security_headers.py
def test_security_headers_present(client):
    r = client.get("/")
    assert "default-src 'self'" in r.headers.get("Content-Security-Policy", "")
    assert r.headers.get("X-Frame-Options") == "DENY"
    assert r.headers.get("X-Content-Type-Options") == "nosniff"
    assert r.headers.get("Referrer-Policy") == "no-referrer"


def test_404_no_stack_trace(client):
    r = client.get("/nonexistent-page")
    body = r.get_data(as_text=True)
    assert r.status_code == 404
    assert "Traceback" not in body
    assert 'File "' not in body


def test_csrf_failure_generic_message(csrf_app):
    c = csrf_app.test_client()
    r = c.post("/register", data={"username": "x", "password": "password123"})
    assert r.status_code == 400
    assert "Traceback" not in r.get_data(as_text=True)
