# validators.py
"""서버측 입력 검증의 단일 진입점 (절대규칙 4).

클라이언트 검증은 UX용일 뿐 신뢰하지 않는다. 모든 검증은 여기서 한 번 더 한다.
각 함수는 (ok: bool, error: str | None) 튜플을 돌려준다.
성공하면 (True, None), 실패하면 (False, "사용자에게 보여줄 메시지").
"""
import re

# username: 영문/숫자/언더스코어 3~20자.
# 화이트리스트 방식 — 허용할 것만 정하고 나머지는 전부 거부한다.
# 블랙리스트(위험문자 제거)는 항상 빠뜨리는 문자가 생겨 뚫린다.
_USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,20}$")

PASSWORD_MIN_LEN = 8
PASSWORD_MAX_LEN = 128  # 상한도 둔다. 초장문 비밀번호로 해시 함수에 DoS를 거는 걸 막는다.


def validate_username(username: str) -> tuple[bool, str | None]:
    if not isinstance(username, str):
        return False, "아이디 형식이 올바르지 않습니다."
    if not _USERNAME_RE.match(username):
        return False, "아이디는 영문/숫자/밑줄 3~20자여야 합니다."
    return True, None


def validate_password(password: str) -> tuple[bool, str | None]:
    if not isinstance(password, str):
        return False, "비밀번호 형식이 올바르지 않습니다."
    if len(password) < PASSWORD_MIN_LEN:
        return False, f"비밀번호는 최소 {PASSWORD_MIN_LEN}자 이상이어야 합니다."
    if len(password) > PASSWORD_MAX_LEN:
        return False, f"비밀번호는 최대 {PASSWORD_MAX_LEN}자까지 가능합니다."
    return True, None


def validate_bio(bio: str) -> tuple[bool, str | None]:
    if not isinstance(bio, str):
        return False, "소개글 형식이 올바르지 않습니다."
    if len(bio) > 500:
        return False, "소개글은 500자 이하여야 합니다."
    return True, None


# --- 상품 ---
PRICE_MAX = 100_000_000


def validate_title(title: str) -> tuple[bool, str | None]:
    if not isinstance(title, str) or not (1 <= len(title.strip()) <= 100):
        return False, "제목은 1~100자여야 합니다."
    return True, None


def validate_description(description: str) -> tuple[bool, str | None]:
    if not isinstance(description, str) or not (1 <= len(description.strip()) <= 2000):
        return False, "설명은 1~2000자여야 합니다."
    return True, None


def validate_price(price_raw: str) -> tuple[bool, str | None, int]:
    """가격 문자열을 정수로 파싱하고 범위를 검사한다.

    성공 시 (True, None, 정수값), 실패 시 (False, 메시지, 0).
    int() 파싱 자체가 '12.5', 'abc', '1e5' 같은 값을 걸러낸다.
    """
    try:
        price = int(price_raw)  # float 금지. 소수점 입력은 여기서 ValueError로 거부된다
    except (ValueError, TypeError):
        return False, "가격은 정수여야 합니다.", 0
    if not (0 <= price <= PRICE_MAX):
        return False, f"가격은 0~{PRICE_MAX:,}원 범위여야 합니다.", 0
    return True, None, price


def validate_report_reason(reason: str) -> tuple[bool, str | None]:
    if not isinstance(reason, str) or not (1 <= len(reason.strip()) <= 500):
        return False, "신고 사유는 1~500자여야 합니다."
    return True, None


def validate_target_type(target_type: str) -> tuple[bool, str | None]:
    if target_type not in ("user", "product"):
        return False, "잘못된 신고 대상입니다."
    return True, None


def validate_message(content: str) -> tuple[bool, str | None]:
    if not isinstance(content, str):
        return False, "메시지 형식이 올바르지 않습니다."
    if not (1 <= len(content) <= 500):
        return False, "메시지는 1~500자여야 합니다."
    return True, None


def validate_search_query(q: str) -> tuple[bool, str | None]:
    if not isinstance(q, str):
        return False, "검색어 형식이 올바르지 않습니다."
    if not (1 <= len(q.strip()) <= 50):
        return False, "검색어는 1~50자여야 합니다."
    return True, None


def escape_like(term: str) -> str:
    r"""LIKE 패턴에서 와일드카드를 이스케이프한다.

    사용자가 '%'나 '_'를 입력하면 LIKE에서 특수문자로 해석된다.
    예: 검색어 '%' 하나로 모든 상품이 매칭되어 status 필터를 우회할 수도 있고,
    '_'는 임의의 한 글자로 동작한다. 백슬래시로 무력화한다.
    쿼리에서는 반드시 ESCAPE '\' 절과 함께 써야 한다.
    """
    return (
        term.replace("\\", "\\\\")  # 백슬래시 자신을 먼저 이스케이프
        .replace("%", "\\%")
        .replace("_", "\\_")
    )


# --- 이미지 업로드 ---
# 확장자와 매직바이트(파일 시그니처)를 함께 본다.
# 확장자만 믿으면 shell.php를 photo.jpg로 바꿔 올리는 우회가 통한다.
_MAGIC_SIGNATURES = {
    "jpg":  [b"\xff\xd8\xff"],
    "jpeg": [b"\xff\xd8\xff"],
    "png":  [b"\x89PNG\r\n\x1a\n"],
    "webp": [b"RIFF"],  # RIFF....WEBP — 아래에서 8~11바이트의 'WEBP'도 추가 확인
}


def validate_image(file_storage, allowed_exts) -> tuple[bool, str | None, str | None]:
    """업로드 파일의 확장자 + 실제 내용(매직바이트)을 검증한다.

    성공 시 (True, None, 정규화된 확장자), 실패 시 (False, 메시지, None).
    """
    if file_storage is None or not file_storage.filename:
        return False, "이미지 파일을 선택하세요.", None

    # 1) 확장자 화이트리스트
    filename = file_storage.filename
    if "." not in filename:
        return False, "확장자가 없는 파일은 허용되지 않습니다.", None
    ext = filename.rsplit(".", 1)[1].lower()
    if ext not in allowed_exts:
        return False, "jpg, png, webp 이미지만 업로드할 수 있습니다.", None

    # 2) 매직바이트 검사 — 파일 앞부분을 실제로 읽어서 시그니처를 확인
    head = file_storage.stream.read(12)
    file_storage.stream.seek(0)  # 뒤에서 저장할 수 있게 스트림 위치 복원

    signatures = _MAGIC_SIGNATURES.get(ext, [])
    if not any(head.startswith(sig) for sig in signatures):
        return False, "파일 내용이 이미지 형식과 일치하지 않습니다.", None

    # webp는 RIFF 컨테이너라 8~11바이트가 정확히 'WEBP'인지 한 번 더 본다
    if ext == "webp" and head[8:12] != b"WEBP":
        return False, "올바른 webp 파일이 아닙니다.", None

    return True, None, ext
