# tests/test_search.py
import re
import urllib.parse

from conftest import register_and_login


def _create(client, title):
    client.post("/product/new",
                data={"title": title, "description": "설명입니다", "price": "1000"})


def _result_count(client, q):
    html = client.get("/search?q=" + urllib.parse.quote(q)).get_data(as_text=True)
    return len(re.findall(r'href="/product/[0-9a-f-]+"', html))


def test_normal_search(app):
    c = register_and_login(app, "seller")
    _create(c, "아이폰 13")
    _create(c, "갤럭시 S22")
    assert _result_count(c, "아이폰") == 1


def test_like_wildcard_percent_escaped(app):
    c = register_and_login(app, "seller")
    for t in ["아이폰", "갤럭시", "맥북"]:
        _create(c, t)
    # '%'가 와일드카드로 작동하면 3건 전부 매칭됨. 이스케이프되면 0건.
    assert _result_count(c, "%") == 0


def test_like_wildcard_underscore_escaped(app):
    c = register_and_login(app, "seller")
    _create(c, "아이폰")
    assert _result_count(c, "_") == 0


def test_search_sqli_no_error(app):
    c = register_and_login(app, "seller")
    _create(c, "아이폰")
    assert _result_count(c, "' OR 1=1--") == 0
