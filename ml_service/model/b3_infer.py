"""b3_infer.py - inference for the exported B3-like model. Standard library only.

No numpy, no scikit-learn, no pickle/joblib. The weights are a flat little-endian float64
file (b3_dev.bin) described by a JSON card (b3_dev.json). The file is refused if its
SHA-256 does not match the card. DEV ONLY: the model is advisory and has not been measured.

Feature pipeline (must match scikit-learn):
  lowercase -> collapse runs of 2+ whitespace to one space -> char n-grams (2..5)
  -> murmurhash3_32(seed 0) -> index = abs(h) % n_features (counts, no sign)
  -> tf = 1 + ln(count) -> * idf -> L2 normalise -> softmax(coef . x + intercept)
"""
import array
import hashlib
import json
import math
import re
import sys
from pathlib import Path
from urllib.parse import unquote

_M = 0xFFFFFFFF
_WS = re.compile(r"\s\s+")


def _rotl(x, r):
    return ((x << r) | (x >> (32 - r))) & _M


def murmurhash3_32(data: bytes, seed: int = 0) -> int:
    """MurmurHash3 x86 32-bit, returned as a signed int32 (same as sklearn.utils.murmurhash3_32)."""
    c1, c2 = 0xCC9E2D51, 0x1B873593
    h = seed & _M
    n = len(data)
    for i in range(0, n - n % 4, 4):
        k = int.from_bytes(data[i:i + 4], "little")
        k = (k * c1) & _M
        k = _rotl(k, 15)
        k = (k * c2) & _M
        h ^= k
        h = _rotl(h, 13)
        h = (h * 5 + 0xE6546B64) & _M
    tail = data[n - n % 4:]
    k = 0
    if len(tail) >= 3:
        k ^= tail[2] << 16
    if len(tail) >= 2:
        k ^= tail[1] << 8
    if len(tail) >= 1:
        k ^= tail[0]
        k = (k * c1) & _M
        k = _rotl(k, 15)
        k = (k * c2) & _M
        h ^= k
    h ^= n
    h ^= h >> 16
    h = (h * 0x85EBCA6B) & _M
    h ^= h >> 13
    h = (h * 0xC2B2AE35) & _M
    h ^= h >> 16
    return h - (1 << 32) if h & 0x80000000 else h


def _decode_input(raw, max_chars):
    # PHAI giong het ml_service/pipeline/common.py::decode_input
    text = raw.replace("+", " ")
    for _ in range(2):
        decoded = unquote(text)
        if decoded == text:
            break
        text = decoded
    return text[:max_chars]


class ModelError(Exception):
    pass


class B3Model:
    def __init__(self, card_path, max_chars: int = 2048):
        card_path = Path(card_path)
        card = json.loads(card_path.read_text(encoding="utf-8"))
        if card.get("format") != "b3-linear-v1":
            raise ModelError("unknown model format: %r" % card.get("format"))
        bin_path = card_path.parent / card["bin_file"]
        raw = bin_path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != card["bin_sha256"]:
            raise ModelError("weights file does not match the SHA-256 in the model card; refusing to load")
        self.card = card
        self.classes = list(card["classes"])
        self.nf = int(card["n_features"])
        self.nmin, self.nmax = (int(x) for x in card["ngram_range"])
        self.max_chars = max_chars
        k = len(self.classes)
        total = self.nf + k * self.nf + k
        if len(raw) != total * 8:
            raise ModelError("weights file has the wrong size")
        arr = array.array("d")
        arr.frombytes(raw)
        if sys.byteorder != "little":
            arr.byteswap()
        self.idf = arr[: self.nf]
        self.coef = [arr[self.nf + i * self.nf: self.nf + (i + 1) * self.nf] for i in range(k)]
        self.intercept = list(arr[self.nf + k * self.nf:])

    def _counts(self, text):
        t = _WS.sub(" ", _decode_input(text, self.max_chars).lower())
        L = len(t)
        counts = {}
        for n in range(self.nmin, min(self.nmax, L) + 1):
            for i in range(L - n + 1):
                idx = abs(murmurhash3_32(t[i:i + n].encode("utf-8"))) % self.nf
                counts[idx] = counts.get(idx, 0) + 1
        return counts

    def decision(self, text):
        counts = self._counts(text)
        scores = list(self.intercept)
        if counts:
            w = {i: (1.0 + math.log(c)) * self.idf[i] for i, c in counts.items()}
            norm = math.sqrt(sum(v * v for v in w.values()))
            if norm > 0:
                for j, cf in enumerate(self.coef):
                    scores[j] += sum(v / norm * cf[i] for i, v in w.items())
        return scores

    def predict_proba(self, text):
        s = self.decision(text)
        m = max(s)
        e = [math.exp(v - m) for v in s]
        z = sum(e)
        return {c: v / z for c, v in zip(self.classes, e)}

    def predict(self, text):
        p = self.predict_proba(text)
        label = max(p, key=p.get)
        return {"label": label, "scores": p, "model": self.card.get("model_id"),
                "status": self.card.get("status"), "claimable": False}
