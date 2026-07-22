# tests/test_products.py
import io

from conftest import register_and_login, raw_db


def _create_product(client, title="노트북", desc="좋은 상품입니다", price="50000", image=None):
    data = {"title": title, "description": desc, "price": price}
    if image:
        data["image"] = image
    return client.post("/product/new", data=data, content_type="multipart/form-data")


def test_create_product(app):
    c = register_and_login(app, "seller")
    assert _create_product(c).status_code == 302
    row = raw_db(app).execute("SELECT COUNT(*) FROM product").fetchone()[0]
    assert row == 1


def test_idor_edit_other_product_forbidden(app):
    seller = register_and_login(app, "seller")
    _create_product(seller)
    pid = raw_db(app).execute("SELECT id FROM product").fetchone()[0]

    attacker = register_and_login(app, "attacker")
    r = attacker.post(f"/product/{pid}/edit",
                      data={"title": "해킹", "description": "x" * 5, "price": "1"})
    assert r.status_code == 403


def test_idor_delete_other_product_forbidden(app):
    seller = register_and_login(app, "seller")
    _create_product(seller)
    pid = raw_db(app).execute("SELECT id FROM product").fetchone()[0]

    attacker = register_and_login(app, "attacker")
    r = attacker.post(f"/product/{pid}/delete")
    assert r.status_code == 403
    # 삭제되지 않음
    assert raw_db(app).execute("SELECT COUNT(*) FROM product").fetchone()[0] == 1


def test_owner_can_edit(app):
    seller = register_and_login(app, "seller")
    _create_product(seller)
    pid = raw_db(app).execute("SELECT id FROM product").fetchone()[0]
    r = seller.post(f"/product/{pid}/edit",
                    data={"title": "수정됨", "description": "설명입니다", "price": "60000"})
    assert r.status_code == 302


def test_fake_image_rejected_by_magic_bytes(app):
    c = register_and_login(app, "seller")
    # .jpg 확장자지만 내용은 PHP → 매직바이트 검사로 거부
    fake = (io.BytesIO(b"<?php system($_GET[c]); ?>"), "shell.jpg")
    r = _create_product(c, title="악성", image=fake)
    assert r.status_code == 400


def test_real_png_accepted_and_renamed(app):
    c = register_and_login(app, "seller")
    png = (io.BytesIO(b"\x89PNG\r\n\x1a\n" + b"\x00" * 20), "photo.png")
    r = _create_product(c, title="정상상품", image=png)
    assert r.status_code == 302
    image_path = raw_db(app).execute(
        "SELECT image_path FROM product WHERE title='정상상품'").fetchone()[0]
    # 원본 파일명이 아니라 uuid로 재생성
    assert image_path and "photo" not in image_path


def test_invalid_price_rejected(app):
    c = register_and_login(app, "seller")
    assert _create_product(c, price="-100").status_code == 400
    assert _create_product(c, price="abc").status_code == 400
