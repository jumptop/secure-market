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
