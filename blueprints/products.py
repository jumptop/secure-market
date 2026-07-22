# blueprints/products.py
import os
import uuid
from datetime import datetime, timezone

from flask import (
    Blueprint, render_template, request, redirect, url_for, flash, g, abort,
    current_app,
)
from werkzeug.utils import secure_filename

from db import get_db
from decorators import login_required
from validators import (
    validate_title, validate_description, validate_price, validate_image,
    validate_search_query, escape_like,
)

PAGE_SIZE = 20

bp = Blueprint("products", __name__)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _load_product_or_404(product_id):
    db = get_db()
    product = db.execute(
        "SELECT * FROM product WHERE id = ?", (product_id,)
    ).fetchone()
    if product is None:
        abort(404)
    return product


@bp.route("/dashboard")
@login_required
def dashboard():
    db = get_db()
    # 목록은 이름(title)만. 상세 정보는 상세 페이지에서(25p 요구사항).
    # blocked 상품은 목록에서 제외한다.
    products = db.execute(
        "SELECT id, title, price, image_path FROM product "
        "WHERE status = 'active' ORDER BY created_at DESC LIMIT 50"
    ).fetchall()
    return render_template("dashboard.html", products=products)


@bp.route("/search")
def search():
    q = request.args.get("q", "")

    ok, err = validate_search_query(q)
    if not ok:
        # 검색어가 비었거나 너무 길면 빈 결과 + 메시지
        if q:
            flash(err)
        return render_template("search.html", q=q, products=[], page=1, has_next=False)

    # 페이지 번호 파싱 (음수/문자 방어)
    try:
        page = max(1, int(request.args.get("page", "1")))
    except (ValueError, TypeError):
        page = 1
    offset = (page - 1) * PAGE_SIZE

    # LIKE 값에만 검색어를 넣고, 와일드카드는 이스케이프.
    # 파라미터 바인딩(?)은 '값'만 안전하게 하지, LIKE의 %/_ 의미까지 막지는 않는다.
    # 그래서 escape_like + ESCAPE '\' 를 함께 쓴다.
    pattern = f"%{escape_like(q.strip())}%"

    db = get_db()
    # LIMIT+1 로 한 개 더 가져와서 '다음 페이지 있음'을 판단한다.
    rows = db.execute(
        "SELECT id, title, price, image_path FROM product "
        "WHERE title LIKE ? ESCAPE '\\' AND status = 'active' "
        "ORDER BY created_at DESC LIMIT ? OFFSET ?",
        (pattern, PAGE_SIZE + 1, offset),
    ).fetchall()

    has_next = len(rows) > PAGE_SIZE
    products = rows[:PAGE_SIZE]
    return render_template("search.html", q=q, products=products,
                           page=page, has_next=has_next)


@bp.route("/product/new", methods=["GET", "POST"])
@login_required
def new():
    if request.method == "POST":
        title = request.form.get("title", "")
        description = request.form.get("description", "")
        price_raw = request.form.get("price", "")

        # 1) 텍스트 필드 검증
        for validator, value in (
            (validate_title, title),
            (validate_description, description),
        ):
            ok, err = validator(value)
            if not ok:
                flash(err)
                return render_template("product_new.html"), 400

        ok, err, price = validate_price(price_raw)
        if not ok:
            flash(err)
            return render_template("product_new.html"), 400

        # 2) 이미지 처리 (선택 사항 — 없으면 image_path=None)
        image_path = None
        file = request.files.get("image")
        if file and file.filename:
            ok, err, ext = validate_image(
                file, current_app.config["ALLOWED_IMAGE_EXTENSIONS"]
            )
            if not ok:
                flash(err)
                return render_template("product_new.html"), 400

            # 저장 파일명은 uuid로 재생성한다. 원본 파일명을 그대로 쓰면
            # 경로 조작(../../)이나 파일명 충돌/덮어쓰기가 가능하다.
            # secure_filename은 2차 방어. 실제 이름은 uuid라 예측·조작 불가.
            safe_name = f"{uuid.uuid4().hex}.{ext}"
            _ = secure_filename(safe_name)  # 형식상 한 번 더 정규화
            save_path = os.path.join(current_app.config["UPLOAD_FOLDER"], safe_name)
            file.save(save_path)
            # DB엔 파일명만 저장. 절대경로를 저장하면 서버 구조가 샌다.
            image_path = safe_name

        db = get_db()
        product_id = str(uuid.uuid4())
        db.execute(
            "INSERT INTO product "
            "(id, title, description, price, image_path, seller_id, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (product_id, title.strip(), description.strip(), price,
             image_path, g.user["id"], _now_iso()),
        )
        db.commit()
        return redirect(url_for("products.detail", product_id=product_id))

    return render_template("product_new.html")


@bp.route("/product/<product_id>")
def detail(product_id):
    product = _load_product_or_404(product_id)

    # blocked 상품은 소유자·관리자만 볼 수 있다.
    if product["status"] == "blocked":
        viewer_id = g.user["id"] if getattr(g, "user", None) else None
        is_owner = viewer_id == product["seller_id"]
        is_admin = bool(g.user["is_admin"]) if getattr(g, "user", None) else False
        if not (is_owner or is_admin):
            abort(404)  # 존재 자체를 숨긴다

    db = get_db()
    seller = db.execute(
        "SELECT id, username FROM user WHERE id = ?", (product["seller_id"],)
    ).fetchone()
    return render_template("product_detail.html", product=product, seller=seller)


@bp.route("/product/<product_id>/edit", methods=["POST"])
@login_required
def edit(product_id):
    product = _load_product_or_404(product_id)

    # 소유권 검사 (IDOR 방어, 절대규칙 7).
    # "로그인했다"와 "이 상품의 주인이다"는 다르다.
    # 이게 없으면 URL의 id만 바꿔 남의 상품을 수정할 수 있다.
    if product["seller_id"] != g.user["id"]:
        abort(403)

    title = request.form.get("title", "")
    description = request.form.get("description", "")
    price_raw = request.form.get("price", "")

    ok, err = validate_title(title)
    if not ok:
        flash(err); return redirect(url_for("products.detail", product_id=product_id))
    ok, err = validate_description(description)
    if not ok:
        flash(err); return redirect(url_for("products.detail", product_id=product_id))
    ok, err, price = validate_price(price_raw)
    if not ok:
        flash(err); return redirect(url_for("products.detail", product_id=product_id))

    db = get_db()
    db.execute(
        "UPDATE product SET title = ?, description = ?, price = ? WHERE id = ?",
        (title.strip(), description.strip(), price, product_id),
    )
    db.commit()
    flash("상품이 수정되었습니다.")
    return redirect(url_for("products.detail", product_id=product_id))


@bp.route("/product/<product_id>/delete", methods=["POST"])
@login_required
def delete(product_id):
    product = _load_product_or_404(product_id)

    # 소유자 또는 관리자만 삭제 가능.
    is_owner = product["seller_id"] == g.user["id"]
    is_admin = bool(g.user["is_admin"])
    if not (is_owner or is_admin):
        abort(403)

    db = get_db()
    db.execute("DELETE FROM product WHERE id = ?", (product_id,))
    db.commit()
    flash("상품이 삭제되었습니다.")
    return redirect(url_for("products.dashboard"))
