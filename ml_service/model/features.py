"""Features. Input is the pipeline's request_input (already percent-decoded by common.decode_input)."""
from __future__ import annotations

import html
import re
import unicodedata

import numpy as np
from sklearn.feature_extraction.text import HashingVectorizer, TfidfTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

_ENT = re.compile(r"&(#x?[0-9a-fA-F]+|[a-zA-Z]+);")      # entities WITH ';' only: "&not=1" must stay as is
_WS = re.compile(r"\s+")
_CHARS = "%+&=/'\"<>()-;#*@_.,:?!"


def norm(text: str) -> str:
    s = _ENT.sub(lambda m: html.unescape(m.group(0)), text)
    return _WS.sub(" ", unicodedata.normalize("NFKC", s).lower()).strip()


def style_row(t: str) -> list:
    """Format-only features. Deliberately includes cues like 'starts with /': this is the source-shortcut baseline."""
    n = len(t) or 1
    return [np.log1p(len(t)), *(t.count(c) / n for c in _CHARS),
            sum(c.isdigit() for c in t) / n, sum(c.isalpha() for c in t) / n,
            sum(c.isupper() for c in t) / n, sum(c.isspace() for c in t) / n, float(t.startswith("/"))]


def style_matrix(texts) -> np.ndarray:
    return np.array([style_row(t) for t in texts], dtype=np.float64).reshape(len(texts), -1)


def ngram_lr(cfg: dict):
    """B3: hashed char n-grams -> tf-idf -> logistic regression. IDF is fit inside the pipeline (train only)."""
    return make_pipeline(
        HashingVectorizer(analyzer="char", ngram_range=tuple(cfg["ngram"]), n_features=cfg["n_features"],
                          alternate_sign=False, lowercase=False, norm=None),
        TfidfTransformer(sublinear_tf=True),
        LogisticRegression(C=cfg["C"], class_weight="balanced", max_iter=cfg["max_iter"]))
