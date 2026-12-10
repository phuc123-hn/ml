"""guard_xss_hints.py - tin hieu XSS bo sung cho Guard. Chi dung thu vien chuan.

Muc dich: bat cac kieu ne tranh ma mo hinh B3 dang yeu (thuoc tinh su kien nhu onload=, thuc the HTML
nhu &#x61;). Day la GOI Y de ban gan vao luat Guard, chua duoc do tren du lieu that.
Dung:  from guard_xss_hints import xss_hints ;  hits = xss_hints(path + "?" + query)
Tra ve danh sach ma ly do (rong = khong thay dau hieu). Chay file nay de tu kiem tra.
"""
import html
import re
from urllib.parse import unquote

_DANGEROUS_TAG = re.compile(r"<\s*/?\s*(script|iframe|object|embed)\b", re.I)
_TAG_WITH_HANDLER = re.compile(r"<\s*[a-z][a-z0-9]*\b[^>]*?[\s/\"'`]on[a-z]{3,20}\s*=", re.I)
_JS_URL_ATTR = re.compile(r"\b(href|src|action|formaction|data)\s*=\s*[\"']?\s*javascript\s*:", re.I)


def normalize(raw, max_chars=2048):
    """Giai ma URL toi da 3 vong, roi giai thuc the HTML toi da 2 vong."""
    t = raw.replace("+", " ")
    for _ in range(3):
        d = unquote(t)
        if d == t:
            break
        t = d
    for _ in range(2):
        d = html.unescape(t)
        if d == t:
            break
        t = d
    return t[:max_chars]


def xss_hints(raw):
    t = normalize(raw)
    hits = []
    if _DANGEROUS_TAG.search(t):
        hits.append("xss_dangerous_tag")
    if _TAG_WITH_HANDLER.search(t):
        hits.append("xss_event_handler")
    if _JS_URL_ATTR.search(t):
        hits.append("xss_javascript_url")
    return hits


if __name__ == "__main__":
    ATTACK = [  # du lieu gia
        "/s?q=<script>alert(1)</script>",
        "/s?q=<svg onload=alert(1)>",
        "/s?q=<body onload=alert(1)>",
        "/s?q=<iframe src=javascript:alert(1)>",
        "/s?q=<details open ontoggle=alert(1)>",
        "/s?q=<a href=javascript:alert(1)>x</a>",
        "/s?q=<input onfocus=alert(1) autofocus>",
        "/search?q=<svG/onload=&#x61;&#x6C;&#x65;&#x72;&#x74;(1)>",
        "/search?q=%253CsvG%252Fonload%253D%2526%2523x61%253B%2526%2523x6C%253B%2526%2523x65%253B%2526%2523x72%253B%2526%2523x74%253B%25281%2529%253E",
    ]
    BENIGN = [
        "/", "/products?category=headphones&page=2", "/search?q=O'Brien", "/products?online=1&option=2",
        "/search?q=javascript: the good parts", "/blog/post?id=42&ref=newsletter",
        "/search?q=a < b and c > d", "/search?q=Tom &amp; Jerry", "/search?q=tai+nghe+khong+day",
    ]
    miss = [r for r in ATTACK if not xss_hints(r)]
    fp = [r for r in BENIGN if xss_hints(r)]
    for r in ATTACK:
        print("BAT  ", xss_hints(r), r[:70])
    print("bo sot:", len(miss), "/", len(ATTACK), "| bat nham:", len(fp), "/", len(BENIGN))
    for r in fp:
        print("BAT NHAM:", r)
