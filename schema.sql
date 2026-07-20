-- Default Foreign Key Setting On
PRAGMA foregin_keys = ON

-- 
DROP TABLE IF EXISTS audit_log;
DROP TABLE IF EXISTS transfer;
DROP TABLE IF EXISTS message;
DROP TABLE IF EXISTS report;
DROP TABLE IF EXISTS product;
DROP TABLE IF EXISTS user;

-- User
CREATE TABLE user (
    id  TEXT PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL, -- 평문 저장 금지, scrypt 해시 문자열
    bio TEXT NOT NULL DEFAULT '',
    balance INTEGER NOT NULL DEFAULT 0, -- 가상화폐, float 금지
    is_admin INTEGER NOT NULL DEFAULT 0, -- 0|1, 회원가입 폼으로 절대 세팅 불가
    status TEXT NOT NULL DEFAULT 'active'
    failed_logins   INTEGER NOT NULL DEFAULT 0,       -- 브루트포스 방어용 카운터
    locked_until    TEXT,                             -- ISO8601. NULL이면 잠금 없음
    created_at      TEXT NOT NULL,

    -- CHECK로 잘못된 값이 애초에 못 들어가게 막는다.
    -- 애플리케이션 검증(validators.py)과 이중 방어 — 한쪽에 구멍이 나도 다른 쪽이 막는다.
    CHECK (status IN ('active', 'dormant', 'banned')),
    CHECK (is_admin IN (0, 1)),
    CHECK (balance >= 0)-- 음수 잔액은 어떤 경로로도 존재하면 안 된다
);

-- 대소문자 구분 없는 중복 가입(Admin vs admin)을 DB 레벨에서 차단.
CREATE UNIQUE INDEX idx_user_username_nocase ON user(LOWER(username));

-- product
CREATE TABLE product (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    price INTEGER NOT NULL,
    image_path TEXT,
    seller_id TEXT NOT NULL REFERENCES user(id),
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL,

    CHECK (status IN ('active', 'blocked', 'sold')),
    CHECK (price >= 0 AND price <= 100000000),
    CHECK (LENGTH(title) BETWEEN 1 AND 100),
    CHECK (LENGTH(description) BETWEEN 1 AND 2000)
);

CREATE INDEX idx_product_title ON product(title);
CREATE INDEX idx_product_seller ON product(seller_id);
CREATE INDEX idx_product_status ON product(status, created_at DESC);

-- report
CREATE TABLE report (
    id TEXT PRIMARY KEY,
    reporter_id TEXT NOT NULL REFERENCES user(id),
    target_type TEXT NOT NULL,
    target_id TEXT NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL,

    CHECK (target_type IN ('user', 'product')),
    CHECK (LENGTH(reason) BETWEEN 1 AND 500),

    -- 1명당 하나의 타겟에게만 신고 가능 / 없다면 한명이 같은 대상을 5번 신고하여 사용자 휴면 처리 가능
    UNIQUE (retporter_id, target_type, target_id)
);

CREATE INDEX idx_report_target ON report(target_type, target_id); -- 누적 신고 수 집계
CREATE INDEX idx_report_reporter ON report(reporter_id, created_at); -- 일일 신고 한도 검사용

-- chat message
CREATE TABLE message (
    id TEXT PRIMARY KEY,
    room TEXT NOT NULL,
    sender_id TEXT NOT NULL REFERENCES user(id),
    content TEXT NOT NULL,
    created_at TEXT NOT NULL,
    CHECK (LENGTH(content) BETWEEN 1 AND 500)
);

CREATE INDEX idx_message_room ON message(room, created_at);

-- transfer money
CREATE TABLE transfer (
    id TEXT PRIMARY KEY,
    from_id TEXT NOT NULL REFERENCES user(id),
    to_id TEXT NOT NULL REFERENCES user(id),
    amount INTEGER NOT NULL,
    memo TEXT,
    created_at TEXT NOT NULL,

    CHECK (amount > 0), -- 0원//음수 송금 막기
    CHECK (from_id <> to_id)
);

CREATE INDEX idx_transfer_from ON transfer(from_id, created_at DESC);
CREATE INDEX idx_transfer_to ON transfer(to_id, created_at DESC);

-- Audit Log
CREATE TABLE audit_log (
    id TEXT PRIMARY KEY,
    actor_id TEXT REFERENCES user(id),
    action TEXT NOT NULL,
    target TEXT,
    detail TEXT,
    ip TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX idx_audit_created ON audit_log(created_at DESC);
CREATE INDEX idx_audit_actor ON audit_log(actor_id, created_at DESC);