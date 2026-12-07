"""Shared helpers for the M1 data pipeline (Python standard library only)."""
from __future__ import annotations

import csv
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import unquote


def set_csv_limit() -> None:
    """Allow very long CSV fields (SR-BH has long headers/cookies)."""
    csv.field_size_limit(2**31 - 1)


def sha256_file(path, chunk: int = 1 << 20) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            block = fh.read(chunk)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def short_hash(text: str) -> str:
    return sha256_text(text)[:16]


def load_config(path) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def config_hash(cfg: dict) -> str:
    return sha256_text(json.dumps(cfg, sort_keys=True, ensure_ascii=False))


def decode_input(raw: str, max_chars: int) -> tuple[str, bool]:
    """Percent-decode up to twice ('+' becomes a space first), then truncate."""
    text = raw.replace("+", " ")
    for _ in range(2):
        decoded = unquote(text)
        if decoded == text:
            break
        text = decoded
    truncated = len(text) > max_chars
    return text[:max_chars], truncated


_HEX = re.compile(r"[0-9a-f]{8,}")
_DIGITS = re.compile(r"[0-9]+")
# A word touching a quote is a literal ("'ab'", "x'", '"alert(1)"'): mask it. Works even when
# the opening quote is unbalanced, as in the classic "' or 'a'='a" form.
_QUOTE_WORD = re.compile(r"(?<=['\"])[a-z0-9_]{1,40}|[a-z0-9_]{1,40}(?=['\"])")
_WS = re.compile(r"\s+")


def skeleton(text: str) -> str:
    """Heuristic template of a request: literals, numbers and hex are masked.

    Requests with the same skeleton are treated as one group, so near-identical
    requests never land on both sides of a split. This is a heuristic: it does not
    prove that no near-duplicates cross splits.
    """
    s = text.lower()
    s = _QUOTE_WORD.sub("s", s)
    s = _HEX.sub("h", s)
    s = _DIGITS.sub("0", s)
    s = _WS.sub(" ", s).strip()
    return s[:512]


# Patterns scanned in request_input. Matches are COUNTED, never printed.
SECRET_PATTERNS = {
    "password_param": re.compile(r"(?i)\b(pass(word|wd)?|pwd)\s*=\s*[^&\s]+"),
    "auth_keyword": re.compile(r"(?i)\b(authorization|bearer)\b"),
    "jwt_like": re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\."),
    "email": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z0-9.-]+"),
    "ipv4": re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b"),
    "long_token": re.compile(r"[A-Za-z0-9]{40,}"),
}

FORBIDDEN_FIELDS = (
    "request_cookie", "request_body", "src_ip", "dst_ip", "src_port", "dst_port",
    "request_user_agent", "request_referer", "request_host", "request_origin",
)


# Tokens that carry attack structure. Every other word becomes "w" in the coarse skeleton, so
# requests that differ only by identifiers, product names or random strings share one group.
KEYWORDS = frozenset("""
select union all from where and or not null like sleep benchmark concat char chr order by group having
limit insert update delete drop table information_schema extractvalue updatexml waitfor delay case when
then else end if exists in between is as count version database user schema load_file into outfile
xp_cmdshell cast convert substring substr ascii hex unhex regexp rlike procedure analyse declare exec
execute sysdate pg_sleep dbms_pipe set values join left right inner outer on top rownum dual
script img svg body iframe input details video audio marquee style link object embed form button
textarea src href onerror onload onclick onfocus ontoggle onmouseover onstart onmouseenter
onanimationstart onpointerover alert prompt confirm javascript document cookie eval window location
""".split())

_TOKEN = re.compile(r"[a-z_][a-z0-9_]*")
_W_RUN = re.compile(r"w(?:[ _.\-]w)+")


def coarse_skeleton(text: str) -> str:
    """Template of a request at attack-structure level (see KEYWORDS).

    Coarser than skeleton(): identifiers collapse, keywords, operators and punctuation stay.
    It is still a heuristic and does not prove independence between splits.
    """
    s = skeleton(text)
    s = _TOKEN.sub(lambda m: m.group(0) if m.group(0) in KEYWORDS else "w", s)
    s = _W_RUN.sub("w", s)
    return s[:512]


_FIRST_SEG = re.compile(r"/[a-z0-9_.\-]*")


def mid_skeleton(text: str) -> str:
    """Coarse skeleton prefixed with the first path segment (the 'area' of the site).

    Keeps requests to different areas (e.g. /blog vs /wp-login.php) in different groups while
    still collapsing identifiers inside an area. Inputs that are not paths use the coarse form.
    """
    s = skeleton(text)
    first = ""
    if s.startswith("/"):
        m = _FIRST_SEG.match(s)
        first = m.group(0) if m else ""
    return (first + "|" + coarse_skeleton(text))[:512]


GROUP_FIELDS = {"fine": "skel", "mid": "skel_mid", "coarse": "skel2"}
