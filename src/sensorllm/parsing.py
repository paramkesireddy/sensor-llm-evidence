"""Parse model completions into a candidate label or an abstention.

Pilot-derived with one deliberate fix: word-boundary candidate matching (the pilot's
substring matching false-positives on embedded words, e.g. 'displaying' -> LAYING mention).
Tie-break: longest match at the latest start (pilot's was lexicographic; ties impossible in
our candidate sets). Remaining known limitation: last-mention heuristic vs negation —
quantified by the calibration protocol.

Algorithm (pilot's final parser, with the word-boundary fix above):
1. Normalize: uppercase; collapse runs of ``-``, ``_`` and whitespace to one space
   (so ``lie-to-sit`` and ``LIE_TO_SIT`` both become ``LIE TO SIT``).
2. Remove every ``[...]`` or ``(...)`` span that contains ALL candidate labels
   (echoes of the option list).
3. Scopes in priority order: text after the last ``ANSWER``; else after the last
   ``SUMMARY``; else the full text. Use the first scope containing any candidate.
4. Return the candidate mentioned LAST in that scope; ``None`` (abstention) if no
   scope contains a candidate.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

_SEP_RE = re.compile(r"[-_\s]+")
_SPAN_RE = re.compile(r"\[[^\[\]]*\]|\([^()]*\)")


def normalize(text: str) -> str:
    """Uppercase and collapse ``[-_\\s]+`` to a single space."""
    return _SEP_RE.sub(" ", text.upper())


def _pattern(norm_label: str) -> re.Pattern[str]:
    return re.compile(r"\b" + re.escape(norm_label) + r"\b")


def _strip_option_echoes(text: str, pats: Sequence[re.Pattern[str]]) -> str:
    def repl(m: re.Match[str]) -> str:
        span = m.group(0)
        return " " if all(p.search(span) for p in pats) else span

    return _SPAN_RE.sub(repl, text)


def _last_mention(scope: str, cands: Sequence[str], pats: Sequence[re.Pattern[str]]) -> str | None:
    best: tuple[int, int] | None = None
    best_label: str | None = None
    for label, pat in zip(cands, pats, strict=True):
        for m in pat.finditer(scope):
            key = (m.start(), m.end())
            if best is None or key > best:
                best, best_label = key, label
    return best_label


def parse(text: str, cands: Sequence[str]) -> str | None:
    """Return the predicted candidate label (original spelling) or ``None`` to abstain."""
    pats = [_pattern(normalize(c).strip()) for c in cands]
    t = _strip_option_echoes(normalize(text), pats)
    scopes = []
    for key in ("ANSWER", "SUMMARY"):
        k = t.rfind(key)
        if k != -1:
            scopes.append(t[k + len(key) :])
    scopes.append(t)
    for scope in scopes:
        label = _last_mention(scope, cands, pats)
        if label is not None:
            return label
    return None
