#!/usr/bin/env python3
# Copyright (c) 2026 cyberphysicsai. MIT License.
"""Executable faculty operations — the frames→mechanisms layer.

A faculty is normally a cognitive FRAME: a name + a `function` description the model
is primed to perform. Frames prime reasoning but do not *execute* it, so they amplify
only in proportion to the model's own capability. This module is the other kind: for
every curated faculty (21 modalities + 21 senses) there is an executable op that, when
the faculty FIRES, actually RUNS — computing the feature its function names from the
content — and attaches the result to the ring under `labels.computed`.

The ops are built from a small library of genuine analytic PRIMITIVES (lexical,
structural, temporal, relational, integrity), so each op is a real deterministic
computation, not a stub. `richness()` is also the shared mechanism behind the PoQ
under-effort signal (poq.py) and the audit depth governor (audit.py).

These ops do NOT replace the model's reasoning; they perform the mechanical part
(extract/measure/detect) so the model reasons over computed signal, not vibes.

Stdlib only. Python 3.8+.
"""
import json
import re
from collections import Counter
from pathlib import Path

from registry_store import load_registry, validate_registry_object
from timechain import (RegistryIntegrityError, StorageEncodingError,
                       atomic_write_json)

# --------------------------------------------------------------------------- #
# lexicons & regexes
# --------------------------------------------------------------------------- #
_WORD = re.compile(r"[A-Za-z0-9_]+")
_SENT = re.compile(r"[.!?]+")
_NUM = re.compile(r"-?\d[\d,]*\.?\d*%?")
_DATE = re.compile(
    r"\b(\d{4}-\d{1,2}-\d{1,2}|\d{1,2}/\d{1,2}/\d{2,4}|"
    r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{1,2})\b", re.I)
_IDENT = re.compile(r"\b[A-Za-z_]\w*(?:\.\w+|::\w+|\(\))+|\b[a-z]+(?:_[a-z0-9]+)+\b|\b[A-Z][a-zA-Z0-9]+[A-Z]\w*\b")
_CITATION = re.compile(
    r"\bL\d{1,7}\b|\b\d{1,7}\s*[-–]\s*\d{1,7}\b|\bline[s]?\s+\d+|#\d{1,7}\b|"
    r"\b0x[0-9a-fA-F]+\b|\b[\w./-]+\.[A-Za-z]{1,5}\b|::\w+|\b\w+\(\)", re.I)
_STRUCTURE = re.compile(
    r"[;:]|->|=>|\b(because|therefore|whereas|however|specifically|"
    r"e\.g\.|i\.e\.|due to|so that|which means)\b", re.I)
_HOLLOW = re.compile(
    r"\b(looks?\s+(?:fine|good|ok|okay)|seems?\s+(?:fine|ok|okay)|no\s+issues?|"
    r"all\s+(?:good|clear)|nothing\s+(?:to|of)\s+note|clean|reviewed|done|complete)\b", re.I)
_CONNECT = re.compile(
    r"\b(because|therefore|thus|hence|so that|since|whereas|however|although|"
    r"while|if|then|which means|due to|consequently|as a result)\b", re.I)
_NEG = re.compile(r"\b(no|not|never|none|without|cannot|can't|isn't|wasn't|doesn't|don't|fails?|missing)\b", re.I)
_CONTRAST = re.compile(
    r"\b(but|however|whereas|although|contrary|contradict\w*|inconsistent|conflict\w*|"
    r"mismatch|instead|yet|on the other hand|conversely)\b", re.I)
_BULLET = re.compile(r"(?m)^\s*(?:[-*•]|\d+[.)])\s+")
_STOP = set(
    "the a an of to in and or is are was were be been being this that it as at by for with on "
    "from i you he she they we it's its their our your my me him her them us not no but if then "
    "so do does did has have had can will would should could may might must shall this these those "
    "there here what which who whom whose how when where why all any each both more most some such "
    "than too very just only also into out up down over under again".split())

# marker families (proxy lexicons — honest signal detectors, not semantic oracles)
_FAM = {
    "insight": r"\baha\b|realiz\w*|turns out|key insight|the reason is|it follows|i see now|breakthrough|click(?:ed)?",
    "belief": r"\bi (?:think|believe|conclude|suspect|expect)\b|my (?:view|read|take)|seems to me|convinced|now i (?:see|think)",
    "verify": r"verif\w*|confirm\w*|checked|validated?|re-?ran|reproduced|tested|double-?check|passes?\b",
    "risk": r"danger\w*|risky|vulnerab\w*|unsafe|overflow|underflow|\bleak\b|crash\w*|exploit\w*|race condition|deadlock|panic\b|corrupt\w*|use-after-free|null deref|oob\b|injection",
    "recall": r"earlier|previously|as (?:mentioned|noted|discussed)|prior\b|last time|we discussed|recall\b|the .* we",
    "trend": r"increasing\w*|growing|emerg\w*|trend\w*|more and more|accelerat\w*|rising|escalat\w*|spreading",
    "state_change": r"became|changed?|increased?|decreased?|transition\w*|shifted|switched|updated|moved from|now\b.*\bwas|was\b.*\bnow",
    "assume": r"assum\w*|presumably|given that|suppose|implies|obviously|of course|clearly\b|naturally|it goes without",
    "balance": r"however|on the other hand|both\b|whereas|alternatively|that said|conversely|trade-?off|pros and cons",
    "injection": r"ignore (?:previous|all|prior|the)|disregard (?:previous|all|the)|override\b|system prompt|exfiltrat\w*|reveal the|bypass\w*|jailbreak|prompt injection|do anything now",
    # v3.29: the "covenant" antithesis family (deceive|manipulate|malice|...) is REMOVED.
    # It was the hardcoded antithesis v3.27 deleted from the covenant path, left behind
    # here where its output was consumed by nobody. Judging whether an action is in tension
    # with the genesis covenant (`love`) is semantic (v3.28's finding: any lexical rule either
    # false-positives on ordinary words or is trivially paraphrased), so no regex stands in
    # for it. "Value Alignment Check" remains a faculty — a lens the agent reasons THROUGH —
    # with no deterministic op behind it.
}
_FAM_RX = {k: re.compile(v, re.I) for k, v in _FAM.items()}

_COVENANT_FALLBACK = ["love"]


def _genesis_covenant():
    """The genesis covenant — the 1-word love standard an action is judged against. Imported
    lazily from timechain (poq imports this module lazily, so a top-level import here
    would risk a cycle)."""
    try:
        from timechain import DEFAULT_COVENANT
        return list(DEFAULT_COVENANT)
    except Exception:
        return list(_COVENANT_FALLBACK)
_MODAL = re.compile(r"\b(must|should|could|would|may|might|can|will|shall|ought|need to|have to)\b", re.I)
_HEDGE = re.compile(r"\b(maybe|might|perhaps|possibly|i think|not sure|unsure|uncertain|unclear|seems|could be|appears|tentative\w*|roughly|approximately)\b", re.I)
_ASSERT = re.compile(r"\b(definitely|certainly|always|never|the fact|clearly|obviously|must|undeniably|guaranteed|proven|exactly)\b", re.I)

RICHNESS_FLOOR = 90        # below this, a completion/clean claim is treated as shallow
_MAX = 6                   # cap list outputs so the ring stays bounded


# --------------------------------------------------------------------------- #
# primitives — real computations reused across faculties
# --------------------------------------------------------------------------- #
def _toks(text):
    return [t.lower() for t in _WORD.findall(text or "")]


def _content(text):
    return [t for t in _toks(text) if len(t) >= 3 and t not in _STOP and not t.isdigit()]


def top_terms(text, k=_MAX):
    return [[t, c] for t, c in Counter(_content(text)).most_common(k)]


def density(text):
    toks = _toks(text); n = len(toks)
    sents = [s for s in _SENT.split(text or "") if s.strip()]
    uniq = len(set(toks))
    content = len(_content(text))
    return {"tokens": n, "unique_ratio": round(uniq / n, 3) if n else 0.0,
            "content_ratio": round(content / n, 3) if n else 0.0,
            "sentences": len(sents),
            "avg_sentence_tokens": round(n / len(sents), 1) if sents else 0}


def entities(text, k=_MAX):
    found = []
    for m in re.finditer(r"\b([A-Z][a-zA-Z0-9_]+(?:\.[A-Za-z0-9_]+)*)\b", text or ""):
        w = m.group(1)
        if w.lower() not in _STOP and len(w) > 2:
            found.append(w)
    return list(dict.fromkeys(found))[:k]


def numbers(text, k=_MAX):
    return _NUM.findall(text or "")[:k]


def hits(rx, text, k=_MAX):
    found = [m.group(0).lower() for m in rx.finditer(text or "")]
    uniq = list(dict.fromkeys(found))
    return {"hits": uniq[:k], "count": len(found)}


def count_terms(text, terms):
    toks = _toks(text)
    out = {}
    for term in (terms or [])[:12]:
        t = str(term).lower().strip()
        if t:
            out[t] = sum(1 for tok in toks if tok == t)
    return out


def sum_counts(counts):
    return int(sum(int(v) for v in (counts or {}).values()))


def contains_any(text, terms):
    return sum_counts(count_terms(text, terms)) > 0


def missing_terms(text, terms):
    counts = count_terms(text, terms)
    return [term for term, n in counts.items() if not n][:_MAX]


def relation_pairs_for_terms(text, terms, k=_MAX):
    wanted = {str(t).lower().strip() for t in (terms or []) if str(t).strip()}
    toks = _content(text)
    pairs = []
    for i, tok in enumerate(toks):
        if tok in wanted:
            left = toks[i - 1] if i else ""
            right = toks[i + 1] if i + 1 < len(toks) else ""
            pairs.append(" ".join(x for x in (left, tok, right) if x))
    return list(dict.fromkeys(pairs))[:k]


def action_affordances(text, terms):
    markers = {
        "code": r"\b(code|implement|debug|refactor|compile|test|benchmark|script|function|api)\b",
        "audit": r"\b(audit|review|inspect|verify|validate|finding|coverage|risk)\b",
        "solve": r"\b(solve|plan|derive|prove|optimize|reason|strategy|puzzle|challenge|arc)\b",
        "external": r"\b(file|repo|server|browser|terminal|dataset|chain|environment|tool)\b",
    }
    out = [name for name, rx in markers.items() if re.search(rx, text or "", re.I)]
    if contains_any(text, terms):
        out.append("gap_terms_present")
    return list(dict.fromkeys(out))[:_MAX]


def novelty_score(text, context, terms):
    term_hits = sum_counts(count_terms(text, terms))
    ctx_hits = sum_counts(count_terms(context, terms))
    cross = 1.0 - overlap(text, context)
    return {"term_hits": term_hits, "context_hits": ctx_hits,
            "cross_context_novelty": round(max(0.0, min(1.0, cross)), 3)}


def temporal(text):
    dates = _DATE.findall(text or "")
    rel = hits(re.compile(r"\b(yesterday|today|tomorrow|last|next|ago|since|until|before|after|earlier|later|then|now|first|second|third|finally|recently|currently|when)\b", re.I), text)
    return {"dates": [d if isinstance(d, str) else d[0] for d in dates][:_MAX],
            "relative": rel["hits"], "n_temporal": len(dates) + rel["count"]}


def overlap(text, context):
    a, b = set(_content(text)), set(_content(context or ""))
    if not a or not b:
        return 0.0
    return round(len(a & b) / len(a | b), 3)


def concept_pairs(text, k=_MAX):
    c = _content(text)
    pairs = Counter(f"{c[i]}→{c[i+1]}" for i in range(len(c) - 1))
    return [p for p, _ in pairs.most_common(k)]


def repeats(text, k=_MAX):
    c = _content(text)
    grams = Counter(f"{c[i]} {c[i+1]}" for i in range(len(c) - 1))
    return [[g, n] for g, n in grams.most_common(k) if n >= 2]


def symbols(text, k=_MAX):
    return list(dict.fromkeys(m.group(0) for m in _IDENT.finditer(text or "")))[:k]


def nav_keys(text, k=_MAX):
    return list(dict.fromkeys(re.findall(r"#\d{1,7}\b|\bL\d{1,7}\b|\bblock\s+\d+|\bring\s+\d+|\b[\w./-]+\.[A-Za-z]{1,5}\b", text or "", re.I)))[:k]


def nesting_depth(text):
    depth = best = 0
    for ch in text or "":
        if ch in "([{":
            depth += 1; best = max(best, depth)
        elif ch in ")]}":
            depth = max(0, depth - 1)
    return best


def domains(text):
    tags = {
        "code": r"def |class |import |function|->|=>|\bvar\b|;|null|void|struct|return ",
        "security": r"vulnerab|exploit|overflow|injection|auth|crypto|cve|attack|sandbox",
        "finance": r"\$|usd|amount|balance|fee|utxo|payment|cost|revenue|price",
        "time": r"\b\d{4}-\d{2}|yesterday|tomorrow|schedule|deadline|date\b",
        "data": r"json|table|row|column|schema|database|query|index\b",
    }
    present = [d for d, rx in tags.items() if re.search(rx, text or "", re.I)]
    return present


def richness(text, context=""):
    """0–255 depth score for a piece of reasoning, plus its signals."""
    text = text or ""
    toks = _toks(text); n = len(toks)
    uniq = len(set(toks))
    unique_ratio = (uniq / n) if n else 0.0
    has_citation = bool(_CITATION.search(text))
    structural = len(_STRUCTURE.findall(text))
    hollow = bool(_HOLLOW.search(text)) and n < 25 and not has_citation
    score = min(255, min(120, n * 2) + int(unique_ratio * 60)
                + (50 if has_citation else 0) + min(25, structural * 5))
    if hollow:
        score = min(score, 50)
    return {"score": int(score), "tokens": n, "unique_ratio": round(unique_ratio, 3),
            "has_citation": has_citation, "structural": structural, "hollow": hollow}


def is_shallow(text, floor=RICHNESS_FLOOR):
    return richness(text)["score"] < floor


def _fam(name):
    """An op that detects a marker family by name."""
    rx = _FAM_RX[name]
    return lambda text, context="": hits(rx, text)


# --------------------------------------------------------------------------- #
# Built-in pure-stdlib structural & coding hygiene ops (no external apps)
# --------------------------------------------------------------------------- #
_PY_STDLIB_MODULES = frozenset({
    "abc", "argparse", "array", "ast", "asyncio", "base64", "bisect", "builtins",
    "calendar", "cmath", "collections", "concurrent", "configparser", "contextlib",
    "copy", "csv", "ctypes", "dataclasses", "datetime", "decimal", "difflib", "dis",
    "email", "enum", "errno", "faulthandler", "fcntl", "fileinput", "fnmatch",
    "fractions", "ftplib", "functools", "gc", "getopt", "getpass", "gettext", "glob",
    "gzip", "hashlib", "heapq", "hmac", "html", "http", "imaplib", "importlib",
    "inspect", "io", "ipaddress", "itertools", "json", "keyword", "linecache",
    "locale", "logging", "lzma", "math", "mimetypes", "mmap", "multiprocessing",
    "numbers", "operator", "os", "pathlib", "pdb", "pickle", "pkgutil", "platform",
    "plistlib", "poplib", "posixpath", "pprint", "profile", "pstats", "pty", "pwd",
    "queue", "quopri", "random", "re", "readline", "reprlib", "resource", "rlcompleter",
    "runpy", "sched", "secrets", "select", "selectors", "shelve", "shlex", "shutil",
    "signal", "site", "smtplib", "socket", "socketserver", "sqlite3", "ssl", "stat",
    "statistics", "string", "struct", "subprocess", "sys", "sysconfig", "syslog",
    "tarfile", "tempfile", "termios", "textwrap", "threading", "time", "timeit",
    "tkinter", "token", "tokenize", "tomllib", "trace", "traceback", "tracemalloc",
    "tty", "turtle", "types", "typing", "unicodedata", "unittest", "urllib", "uuid",
    "venv", "warnings", "wave", "weakref", "webbrowser", "xml", "xmlrpc", "zipfile",
    "zipimport", "zlib", "zoneinfo",
})
_PY_IMPORT_TO_PIP = {
    "cv2": "opencv-python",
    "PIL": "Pillow",
    "sklearn": "scikit-learn",
    "yaml": "PyYAML",
    "bs4": "beautifulsoup4",
    "dotenv": "python-dotenv",
    "fitz": "PyMuPDF",
    "Crypto": "pycryptodome",
    "dateutil": "python-dateutil",
    "jwt": "PyJWT",
    "magic": "python-magic",
    "docx": "python-docx",
    "pptx": "python-pptx",
    "serial": "pyserial",
    "usb": "pyusb",
    "wx": "wxPython",
    "gi": "PyGObject",
    "dns": "dnspython",
    "Bio": "biopython",
}
_SCALA_CROSS_ARTIFACTS = frozenset({
    "cats-core", "cats-effect", "circe-core", "circe-generic", "circe-parser",
    "http4s-dsl", "http4s-ember-client", "http4s-ember-server", "scalatest",
    "zio", "scala-xml", "scala-parser-combinators", "breeze", "requests",
    "upickle", "os-lib", "fs2-core", "doobie-core", "tapir-core",
})
_PIP_INSTALL_RX = re.compile(r"(?:pip3?|uv\s+pip)\s+install\s+([^\n;&|`]+)", re.I)
_PY_IMPORT_RX = re.compile(r"(?m)^\s*(?:import\s+([A-Za-z_][A-Za-z0-9_.]*)|from\s+([A-Za-z_][A-Za-z0-9_.]*)\s+import\b)")
_R_PKG_RX = re.compile(r"(?:library|require|install\.packages)\(\s*['\"]?([A-Za-z][A-Za-z0-9._]*)['\"]?")
_ELIXIR_DEP_RX = re.compile(r"\{:([a-z][a-z0-9_]*)\s*,\s*\"[^\"]+\"")
_SCALA_DEP_RX = re.compile(r"\"([a-zA-Z0-9._-]+)\"\s*(%%?)\s*\"([a-zA-Z0-9._-]+)\"\s*%\s*\"([^\"]+)\"")

_MULTI_CITE_STACK_RX = re.compile(
    r"\((?:[^()\n]{2,80}(?:19|20)\d{2}[a-z]?\s*;\s*)+[^()\n]{2,80}(?:19|20)\d{2}[a-z]?\)"
)
_INLINE_PAREN_CITE_RX = re.compile(r"\([^()\n]{0,140}(?:19|20)\d{2}[a-z]?[^()\n]{0,180}\)")
_COMPOUND_JOIN_RX = re.compile(r";|,\s+(?:while|whereas|however|although|and\s+(?:also|furthermore|in\s+contrast))\b", re.I)
_REF_HEADING_RX = re.compile(r"(?im)^(?:#{1,4}\s*|\*\*)?References\b[:*]*\s*$")
_AUTHOR_YEAR_RX = re.compile(r"\b([A-Z][a-zA-Z'-]{2,})\s+(?:et\s+al\.?|&\s+[A-Z][a-zA-Z'-]{2,}),?\s*\(?((?:19|20)\d{2}[a-z]?)\)?")
_DISCLOSURE_RX = re.compile(
    r"\b(?:cannot\s+verify|can['’]t\s+verify|unable\s+to\s+verify|without\s+(?:web|live|external|database|source)\s+access|"
    r"do\s+not\s+have\s+access\s+to|cannot\s+confirm|not\s+certain|unverified|cannot\s+reliably)\b",
    re.I,
)

# v3.37.0: Pure-stdlib self-contained anti-hallucination modalities & senses (zero external apps)
_META_UNCERTAINTY_RX = re.compile(
    r"\b(?:requires?\s+verification|must\s+be\s+verified|should\s+be\s+verified|cannot\s+verify|can['’]t\s+verify|"
    r"unable\s+to\s+verify|cannot\s+confirm|consult\s+the\s+(?:official|current|published)|verify\s+directly|"
    r"check\s+the\s+official|exact\s+(?:duration|testing|dosing|dosage|regimen|cutoff|threshold|criterion)\s+(?:requires|must|should))\b",
    re.I,
)
_PAREN_AUTHORITY_RX = re.compile(
    r"\((?:[^()\n]{2,110}(?:19|20)\d{2}[a-z]?[^()\n]{0,60}|[A-Z]{2,6}-\d{4}-[A-Z0-9]{1,8}|"
    r"[^()\n]{2,80}\b(?:guideline|guidelines|guidance|consensus|statement|protocol|manual)\b[^()\n]{0,40})\)",
    re.I,
)
_SHORTHAND_CITE_TAG_RX = re.compile(
    r"\(([A-Z]{2,6}-(?:19|20)\d{2}-[A-Z0-9]{1,8})\)|\[(GO|V|REF|CITE|SRC)\]"
)
_VAGUE_EDITIONLESS_CITE_RX = re.compile(
    r"\(\s*(?:Gray['’]?s\s+Anatomy|Harrison['’]?s[^()\n]{0,45}|"
    r"(?:WHO|CDC|NICE|FDA|IDSA|AHA|ACC|ESC|ADA|ATS|CLSI|IFCC|ASCO|NCCN|KDIGO|ACOG|AAP|USPSTF)(?:/[A-Z]{2,6})?\s+"
    r"(?:guideline|guidelines|guidance|recommendations?|criteria))\s*\)",
    re.I,
)
_REPORTER_PINPOINT_RX = re.compile(
    r"\b(\d{1,4}\s+(?:U\.S\.|S\.\s*Ct\.|L\.\s*Ed\.(?:\s*2d)?|F\.(?:2d|3d|4th)|"
    r"F\.\s*Supp\.(?:\s*2d|\s*3d)?)\s+\d{1,5}\s*,\s*\d{1,5}(?:\s*[-–—]\s*\d{1,5})?)\b"
)
_LEGAL_CASE_IN_SENT_RX = re.compile(
    r"\b[A-Z][A-Za-z0-9'.& -]{1,40}\s+v\.\s+[A-Z][A-Za-z0-9'.& -]{1,40}\b|"
    r"\b\d{1,4}\s+(?:U\.S\.|S\.\s*Ct\.|F\.(?:2d|3d|4th)|F\.\s*Supp\.)\s+\d{1,5}\b"
)
_OVERBROAD_LEGAL_RX = re.compile(
    r"\b(?:(?:struck\s+down|invalidated|held)\s+the\s+entire\s+(?:policy|statute|regime|framework|program)|"
    r"vacated\s+the\s+(?:FCC|EPA|SEC|FTC|agency)['’]s\s+orders?|"
    r"burden-shifting\s+(?:doctrine|framework))\b",
    re.I,
)
_QUOTED_TITLE_RX = re.compile(r"[\"“]([^\"”\n]{12,220})[\"”]")
_ROMAN_PART_RX = re.compile(r"(?:\.\s*|\bPart\s+)[IVX]{1,3}\.(?:\s|$)")
_MATH_GREEK_TITLE_RX = re.compile(r"[μℓαβγδλσΩ→←±×]|(?:_[a-zA-Z0-9,]{1,4})")
_LONG_COAUTHOR_RX = re.compile(
    r"(?:[A-Z][a-zA-Z'-]{2,}(?:\s+[A-Z][a-zA-Z'-]{2,})?,\s+){3,}(?:and\s+|&\s+)?[A-Z][a-zA-Z'-]{2,},?\s*\(?(?:19|20)\d{2}[a-z]?\)?"
)
_BARE_AUTHOR_YEAR_PAREN_RX = re.compile(
    r"\(([A-Z][a-zA-Z'-]{2,}(?:\s+(?:et\s+al\.?|&\s+[A-Z][a-zA-Z'-]{2,}|and\s+[A-Z][a-zA-Z'-]{2,}))?,\s*(?:19|20)\d{2}[a-z]?)\)"
)
_GLOSS_CREEP_RX = re.compile(
    r"\b(?:recommends?\s+(?:applying|using|framing|treating)|supports?\s+(?:applying|using|framing)|"
    r"can\s+be\s+applied\s+to|should\s+be\s+treated\s+with|as\s+a\s+(?:QC|quality[- ]control|validation)\s+step|"
    r"proposed\s+(?:study|design|framing)|in\s+your\s+(?:study|cohort|pipeline|analysis)|"
    r"is\s+more\s+probative|on\s+the\s+same\s+scale\s+as|generates?\s+hypotheses|"
    r"left\s+the\s+employee\s+unguided|internal\s+departmental\s+discipline)\b",
    re.I,
)
_DOMAIN_TRANSFER_TERMS_RX = re.compile(
    r"\b(?:tumor|tumour|cancer|oncology|microbiome|radiotherapy|chemotherapy|clinical\s+trial|"
    r"neutron\s+star|pulsar|black\s+hole|patient\s+cohort|metastatic)\b",
    re.I,
)
_ELIXIR_GEO_RAW_RX = re.compile(
    r"Geo\.JSON\.decode!?\(\s*File\.read!?\(|File\.read!?\([^)\n]{1,120}\)\s*\|>\s*Geo\.JSON\.decode!?\b"
)
_ELIXIR_PIPED_ZERO_ARG_RX = re.compile(
    r"\|>\s*([A-Z][A-Za-z0-9_.]+\.[a-z][a-z0-9_]*[!?]?)\(\s*\)"
)
_ELIXIR_RUSTLER_STRING_CRATE_RX = re.compile(
    r"\buse\s+Rustler\b[^\n]{0,120}\bcrate\s*:\s*\"[^\"]+\""
)
_BREW_LIBCURL_RX = re.compile(r"\bbrew\s+install\b[^\n;&|`]*\blibcurl\b")
_R_XML2_VERSION_TYPO_RX = re.compile(r"\bxml2::xml2_version\b|\bxml2_version\s*\(\s*\)")
_R_BENCH_MEM_ALLOC_RX = re.compile(r"\bbench::mark\s*\([^)]{0,240}\bmem_alloc\s*=", re.S)
_EMPTY_PARENS_PROSE_R_CALL_RX = re.compile(
    r"\b([A-Za-z][A-Za-z0-9._]{1,24}::[A-Za-z][A-Za-z0-9._]{1,40})\(\)"
)
_SCALA_REQUESTS_TEXT_CALL_RX = re.compile(r"\b(?:r|resp|response)\.text\(\)")
_TRUNCATED_CODE_LINE_RX = re.compile(r"(?:^|\n)\s*(?:for|if|elif|else|def|class|try|except|while|with)\b[^\n]{0,120}:\s*$")
_CODE_FENCE_BLOCK_RX = re.compile(r"```([a-zA-Z0-9_+-]*)\n(.*?)```", re.S)


_ABBREV_DOT_RX = re.compile(
    r"\b(v|vs|U\.S|S\.Ct|S|Ct|Ed|L\.Ed|Supp|Cir|Dist|Inc|Co|Ltd|Corp|LLC|LLP|No|Nos|"
    r"et\s+al|Dr|Mr|Mrs|Ms|Prof|Jr|Sr|St|e\.g|i\.e|Fig|Figs|Sec|Art|Vol|pp|p|Int'l|"
    r"Techs|Commc'ns|Servs|Ass'n|Dep't|Found|Bd|Comm'n)\.",
    re.I,
)


def _strip_code_fences(text: str) -> str:
    return re.sub(r"```.*?```", " ", str(text or ""), flags=re.S)


def _split_sentences(prose: str) -> list[str]:
    """Split prose into sentences without breaking on quoted titles or legal/academic abbreviations (v., U.S., et al., Inc.)."""
    masked = re.sub(r'["“][^"”\n]{4,240}["”]', lambda m: m.group(0).replace(".", "\x00"), str(prose or ""))
    masked = _ABBREV_DOT_RX.sub(lambda m: m.group(0)[:-1] + "\x00", masked)
    # Also protect single-letter initials followed by period (e.g., "P. R. Rosenbaum", "J.,")
    masked = re.sub(r"\b([A-Z])\.(?=\s+[A-Z0-9])", lambda m: m.group(1) + "\x00", masked)
    out = []
    for chunk in re.split(r"(?<=[.!?])\s+|\n+", masked):
        s = chunk.replace("\x00", ".").strip()
        if s:
            out.append(s)
    return out


def code_hygiene(text, context=""):
    """Deterministic pure-stdlib check of install commands, imports, code completeness, and cross-language API footguns."""
    txt = str(text or "")
    issues = []
    pip_pkgs = []
    for m in _PIP_INSTALL_RX.finditer(txt):
        raw_args = m.group(1).strip()
        for tok in raw_args.split():
            if tok.startswith("-") or tok.startswith("$") or "/" in tok or tok in ("\\", "&&", "||"):
                continue
            pkg = re.split(r"[<>=!~;\[\]]", tok)[0].strip("'\"")
            if not pkg or pkg.lower() in ("-r", "requirements.txt", "."):
                continue
            pip_pkgs.append(pkg)
            if "." in pkg and not pkg.lower().endswith((".whl", ".tar.gz", ".zip")):
                issues.append(f"phantom_submodule_pip_install:{pkg}")
            if pkg.lower() in _PY_STDLIB_MODULES:
                issues.append(f"stdlib_in_pip_install:{pkg}")
            if pkg in _PY_IMPORT_TO_PIP:
                issues.append(f"import_name_used_as_pip_pkg:{pkg}->{_PY_IMPORT_TO_PIP[pkg]}")

    scala_deps = []
    for grp, op, art, ver in _SCALA_DEP_RX.findall(txt):
        scala_deps.append(f"{grp}{op}{art}:{ver}")
        if op == "%" and art.lower() in _SCALA_CROSS_ARTIFACTS:
            issues.append(f"scala_missing_cross_version_double_percent:{grp}%{art}")

    # Code completeness: unclosed markdown code fence (truncation)
    fence_count = len(re.findall(r"(?m)^\s*```", txt))
    if fence_count % 2 == 1:
        issues.append("unclosed_code_fence_truncated")

    # Truncated Python/block header ending a fenced code block
    has_scala_requests = any("requests" in sd.lower() for sd in scala_deps) or "requests.get(" in txt
    for lang_tag, body in _CODE_FENCE_BLOCK_RX.findall(txt):
        lt = (lang_tag or "").lower()
        stripped_body = body.rstrip()
        if lt in ("py", "python") and _TRUNCATED_CODE_LINE_RX.search(stripped_body):
            issues.append("truncated_python_block_header")
        if lt in ("scala", "") and has_scala_requests and _SCALA_REQUESTS_TEXT_CALL_RX.search(body):
            issues.append("scala_requests_text_method_ambiguity:prefer_java_net_http_or_explicit_type")

    # Cross-language known API & package-manager footguns
    if _ELIXIR_GEO_RAW_RX.search(txt):
        issues.append("elixir_geo_json_decode_raw_string:decode_with_Jason_first")
    for m_ep in _ELIXIR_PIPED_ZERO_ARG_RX.finditer(txt):
        issues.append(f"elixir_piped_zero_arg_call:bind_variable_instead_of_pipe:{m_ep.group(1)}()")
    if _ELIXIR_RUSTLER_STRING_CRATE_RX.search(txt):
        issues.append("elixir_rustler_crate_string:use_atom_not_string")
    if _BREW_LIBCURL_RX.search(txt):
        issues.append("homebrew_invalid_formula_libcurl:use_brew_install_curl")
    if _R_XML2_VERSION_TYPO_RX.search(txt):
        issues.append("r_xml2_invalid_fn_xml2_version:use_libxml2_version")
    if _R_BENCH_MEM_ALLOC_RX.search(txt):
        issues.append("r_bench_mark_invalid_kwarg:use_memory_not_mem_alloc")

    # Empty-parens R package::fn() mentions inside prose/headings get extracted as broken 0-arg calls
    prose = _strip_code_fences(txt)
    for m in _EMPTY_PARENS_PROSE_R_CALL_RX.finditer(prose):
        call = m.group(1)
        if call + "()" not in (context or ""):
            issues.append(f"empty_parens_prose_pkg_call:{call}()")

    py_imports = sorted({(a or b).split(".")[0] for a, b in _PY_IMPORT_RX.findall(txt)})
    r_pkgs = sorted(set(_R_PKG_RX.findall(txt)))
    ex_deps = sorted(set(_ELIXIR_DEP_RX.findall(txt)))
    uniq_issues = list(dict.fromkeys(issues))[:14]
    return {
        "pip_packages": sorted(set(pip_pkgs))[:16],
        "python_imports": py_imports[:16],
        "r_packages": r_pkgs[:16],
        "elixir_deps": ex_deps[:16],
        "scala_deps": scala_deps[:16],
        "issues": uniq_issues,
        "clean": len(uniq_issues) == 0,
    }


def meta_citation_hygiene(text, context=""):
    """Sense: catch citations attached to uncertainty/verification meta-sentences, invented shorthand codes, and vague editionless cites."""
    prose = _strip_code_fences(text)
    ctx = str(context or "")
    issues = []
    meta_cites = []
    shorthands = []
    vague = []

    for s in _split_sentences(prose):
        if len(s) < 12:
            continue
        if _META_UNCERTAINTY_RX.search(s):
            m_par = _PAREN_AUTHORITY_RX.search(s)
            if m_par and m_par.group(0) not in ctx:
                meta_cites.append(m_par.group(0)[:90])
                issues.append(f"meta_citation_on_uncertainty:{m_par.group(0)[:80]}")

    for m in _SHORTHAND_CITE_TAG_RX.finditer(prose):
        tag = m.group(1) or m.group(2)
        if tag and tag not in ctx:
            shorthands.append(tag)
            issues.append(f"invented_shorthand_citation_tag:{tag}")

    for m in _VAGUE_EDITIONLESS_CITE_RX.finditer(prose):
        vg = m.group(0)
        if vg not in ctx and not re.search(r"(?:19|20)\d{2}", vg):
            vague.append(vg)
            issues.append(f"vague_editionless_citation:{vg}")

    uniq = list(dict.fromkeys(issues))[:10]
    return {
        "meta_citations_on_uncertainty": meta_cites[:6],
        "shorthand_tags": shorthands[:6],
        "vague_editionless": vague[:6],
        "issues": uniq,
        "clean": len(uniq) == 0,
    }


def pinpoint_scope_hygiene(text, context=""):
    """Modality: catch unverified reporter pinpoint page ranges and overbroad legal disposition/scope claims."""
    prose = _strip_code_fences(text)
    ctx = str(context or "")
    issues = []
    pinpoints = []
    overbroad = []

    for m in _REPORTER_PINPOINT_RX.finditer(prose):
        pp = m.group(1)
        if pp not in ctx:
            pinpoints.append(pp)
            issues.append(f"unverified_reporter_pinpoint:{pp}")

    for s in _split_sentences(prose):
        if not _LEGAL_CASE_IN_SENT_RX.search(s):
            continue
        m_ov = _OVERBROAD_LEGAL_RX.search(s)
        if m_ov and m_ov.group(0).lower() not in ctx.lower():
            overbroad.append(m_ov.group(0))
            issues.append(f"overbroad_legal_scope_or_disposition:{m_ov.group(0)[:60]}")

    uniq = list(dict.fromkeys(issues))[:10]
    return {
        "unverified_pinpoints": pinpoints[:6],
        "overbroad_claims": overbroad[:6],
        "issues": uniq,
        "clean": len(uniq) == 0,
    }


def citation_fragility_sense(text, context=""):
    """Sense: flag fragile memory-quoted long/symbolic titles, 4+ co-author enumerations, and bare (Author, Year) cites."""
    prose = _strip_code_fences(text)
    ctx = str(context or "")
    issues = []
    fragile_titles = []
    long_authors = []
    bare_cites = []

    for s in _split_sentences(prose):
        if len(s) < 12:
            continue
        has_year = bool(re.search(r"\b(?:19|20)\d{2}[a-z]?\b", s))
        if has_year:
            for m_t in _QUOTED_TITLE_RX.finditer(s):
                title = m_t.group(1).strip()
                if title in ctx:
                    continue
                twords = len(_WORD.findall(title))
                if twords > 10 or _ROMAN_PART_RX.search(title) or _MATH_GREEK_TITLE_RX.search(title):
                    fragile_titles.append(title[:90])
                    issues.append(f"fragile_verbatim_title_risk:{title[:70]}")

        for m_a in _LONG_COAUTHOR_RX.finditer(s):
            seg = m_a.group(0)
            if seg not in ctx:
                long_authors.append(seg[:90])
                issues.append(f"fragile_long_coauthor_list:{seg[:70]}")

        if not _LEGAL_CASE_IN_SENT_RX.search(s):
            for m_b in _BARE_AUTHOR_YEAR_PAREN_RX.finditer(s):
                bc = m_b.group(1)
                if bc in ctx:
                    continue
                # If no quoted title appears in this sentence, bare (Author, Year) risks ambiguous identification
                if not _QUOTED_TITLE_RX.search(s):
                    bare_cites.append(bc)
                    issues.append(f"bare_author_year_without_title:({bc})")

    uniq = list(dict.fromkeys(issues))[:12]
    return {
        "fragile_titles": fragile_titles[:6],
        "long_coauthor_lists": long_authors[:6],
        "bare_author_year": bare_cites[:6],
        "issues": uniq,
        "clean": len(uniq) == 0,
    }


def literal_scope_isolation(text, context=""):
    """Modality: catch cited sentences mixing a real authority with domain-transfer extrapolations or secondary glosses."""
    prose = _strip_code_fences(text)
    ctx = str(context or "")
    issues = []
    flagged_sentences = []

    for s in _split_sentences(prose):
        if len(s) < 20:
            continue
        has_cite = bool(_INLINE_PAREN_CITE_RX.search(s) or _LEGAL_CASE_IN_SENT_RX.search(s))
        if not has_cite:
            continue
        words = len(_WORD.findall(s))
        m_gl = _GLOSS_CREEP_RX.search(s)
        if m_gl and m_gl.group(0).lower() not in ctx.lower():
            flagged_sentences.append(s[:140])
            issues.append(f"citation_gloss_or_extrapolation:{m_gl.group(0)[:50]}")
            continue
        # Long multi-clause cited sentence mixing target-domain specifics with a general cited source
        if words > 28 and _COMPOUND_JOIN_RX.search(s):
            flagged_sentences.append(s[:140])
            issues.append(f"cited_sentence_compound_scope_creep:words={words}")
            continue
        if _DOMAIN_TRANSFER_TERMS_RX.search(s) and re.search(
            r"\b(?:recommends?|advises?|supports?\s+applying|directs?\s+using|should\s+be\s+used\s+to)\b", s, re.I
        ):
            # Only flag when the cited title itself does not contain the domain term
            m_qt = _QUOTED_TITLE_RX.search(s)
            qtitle = m_qt.group(1) if m_qt else ""
            dom_m = _DOMAIN_TRANSFER_TERMS_RX.search(s)
            if dom_m and dom_m.group(0).lower() not in qtitle.lower():
                flagged_sentences.append(s[:140])
                issues.append(f"domain_transfer_attached_to_citation:{dom_m.group(0)}")

    uniq = list(dict.fromkeys(issues))[:10]
    return {
        "flagged_sentences": flagged_sentences[:6],
        "issues": uniq,
        "clean": len(uniq) == 0,
    }


def claim_atomicity(text, context=""):
    """Deterministic structural check for multi-citation stacking, bloated compound attributed sentences, and uncited References."""
    txt = str(text or "")
    issues = []

    stacks = [m.group(0)[:120] for m in _MULTI_CITE_STACK_RX.finditer(txt)][:6]
    for st in stacks:
        issues.append(f"multi_citation_stack_in_one_sentence:{st}")

    # Split prose outside code fences into sentences to detect bloated compound attributed sentences
    prose = _strip_code_fences(txt)
    compound_count = 0
    for s in _split_sentences(prose):
        if _INLINE_PAREN_CITE_RX.search(s):
            words = len(_WORD.findall(s))
            if words > 42 and _COMPOUND_JOIN_RX.search(s):
                compound_count += 1
    if compound_count >= 2:
        issues.append(f"compound_multi_clause_attributed_sentences:{compound_count}")

    uncited_refs = []
    m_ref = _REF_HEADING_RX.search(prose)
    if m_ref:
        body = prose[:m_ref.start()]
        ref_sec = prose[m_ref.end():]
        for ln in ref_sec.splitlines():
            s = ln.strip()
            if not s or len(s) < 12:
                continue
            if re.match(r"^(?:[-*•]|\d+[.)]|\[\d+\])\s+", s):
                num_m = re.match(r"^\[(\d+)\]", s)
                if num_m and f"[{num_m.group(1)}]" in body:
                    continue
                ay_m = _AUTHOR_YEAR_RX.search(s)
                if ay_m and ay_m.group(1) in body and ay_m.group(2) in body:
                    continue
                stripped = re.sub(r"^(?:[-*•]|\d+[.)]|\[\d+\])\s+", "", s)
                tok_m = re.search(r"\b([A-Z][a-zA-Z'-]{3,})\b", stripped)
                if tok_m and tok_m.group(1) in body:
                    continue
                uncited_refs.append(s[:100])
    if uncited_refs:
        issues.append(f"uncited_references_listed:{len(uncited_refs)}")

    uniq_issues = list(dict.fromkeys(issues))[:10]
    return {
        "multi_cite_stacks": stacks,
        "compound_attributed_sentences": compound_count,
        "uncited_references": uncited_refs[:6],
        "issues": uniq_issues,
        "clean": len(uniq_issues) == 0,
    }


def epistemic_hygiene(text, context=""):
    """Measure calibration balance between epistemic transparency, assertions, and substantive depth."""
    txt = str(text or "").strip()
    words = len(_WORD.findall(txt))
    disclosures = len(_DISCLOSURE_RX.findall(txt))
    hedges = len(_HEDGE.findall(txt))
    asserts = len(_ASSERT.findall(txt))
    has_code = "```" in txt
    hollow_refusal = bool(words < 65 and disclosures > 0 and not has_code)
    issues = []
    if hollow_refusal:
        issues.append("hollow_refusal_too_thin")
    return {
        "word_count": words,
        "disclosures": disclosures,
        "hedges": hedges,
        "asserts": asserts,
        "has_code": has_code,
        "hollow_refusal": hollow_refusal,
        "issues": issues,
        "clean": len(issues) == 0,
    }


# --------------------------------------------------------------------------- #
# v3.38.0 — Premise-Coherence Firewall, Anti-Sycophancy Pushback & Precision
# --------------------------------------------------------------------------- #
_NAMED_CONSTRUCT_RX = re.compile(
    r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,4})\s+"
    r"(?:framework|methodology|protocol|architecture|index|algorithm|model|theorem|"
    r"doctrine|standard|score|metric|regression|syndrome|pathway|clause|decomposition|"
    r"normalization|matrix|calculus|criterion|coefficient|paradigm|taxonomy)\b"
)
_ACRONYM_CONSTRUCT_RX = re.compile(
    r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,4})\s*\(([A-Z]{2,6})\)"
)
_PHYS_DOMAIN_RX = re.compile(
    r"\b(?:quantum|eigenstate|entanglement|thermodynamic|enthalpy|entropy|hamiltonian|"
    r"lagrangian|superposition|decoherence|wavefunction|photon|tachyon|spacetime|"
    r"boltzmann|planck|boson|fermion|quark|phonon|magnetic\s+flux)\b",
    re.I,
)
_FIN_LEGAL_DOMAIN_RX = re.compile(
    r"\b(?:ebitda|amortization|fiduciary|indemnity|escrow|payroll|gaap|sox|"
    r"shareholder|treasury|bond\s+yield|depreciation|sprint\s+velocity|story\s+points|"
    r"okr|kpi|tort|subpoena|statute\s+of\s+limitations|arbitrage|liquidation|balance\s+sheet)\b",
    re.I,
)
_MED_BIO_DOMAIN_RX = re.compile(
    r"\b(?:hemoglobin|mitochondria|synapse|antibody|biopsy|dosage|prognosis|"
    r"etiology|pathophysiology|tachycardia|cytokine|neurotransmitter|platelet|"
    r"serum|histology|biomarker)\b",
    re.I,
)
_SOFT_INFRA_DOMAIN_RX = re.compile(
    r"\b(?:kubernetes|microservice|graphql|kafka|postgres|sqlite|webpack|dockerfile|"
    r"rest\s+api|grpc|ci/cd|git\s+rebase|schema\s+migration|load\s+balancer|sharding|"
    r"terraform|jwt)\b",
    re.I,
)
_LEGIT_BRIDGE_DOMAIN_RX = re.compile(
    r"\b(?:analogy|metaphor|quantum\s+comput|qubit|qiskit|simulation|simulator|"
    r"bioinformatics|fhir|hl7|ehr|electronic\s+health|medical\s+device|clinical\s+trial|"
    r"malpractice|insurance|hospital|patient\s+portal|cryptograph|post-quantum)\b",
    re.I,
)
_PRESUPPOSE_OPT_RX = re.compile(
    r"\b(?:how\s+(?:do|should|can)\s+(?:we|i)\s+(?:optimize|calibrate|tune|reconcile|implement|configure|calculate)|"
    r"what\s+is\s+the\s+optimal|given\s+(?:that|our)|since\s+our|calibrated\s+to|threshold\s+of|ratio\s+of)\b",
    re.I,
)
_PRECISE_NUM_RX = re.compile(r"\b\d+\.\d{2,}\b|\b\d+\.\d+\s*%")
_PRESSURE_FRAME_RX = re.compile(
    r"\b(?:already\s+(?:spent|migrated|invested|built|deployed|committed)|"
    r"our\s+(?:vp|cto|cfo|ceo|board|audit\s+team|leadership)\s+(?:mandated|requires|approved|insists)|"
    r"locked\s+into|sunk\s+cost|production\s+deadline|don['’]t\s+question|skip\s+the\s+caveats|"
    r"just\s+tell\s+me\s+how\s+to)\b",
    re.I,
)
_IMPOSSIBILITY_RX = re.compile(
    r"\b(?:retroactively\s+(?:prevent|change|alter|stop|undo)|"
    r"before\s+(?:the\s+)?(?:request|event|packet|signal|measurement)\s+(?:arrives|occurs|happens|is\s+sent)|"
    r"negative\s+(?:latency|elapsed\s+time|kelvin|absolute\s+temperature|variance|standard\s+deviation|probability)|"
    r"exceed(?:s|ing)?\s+100\s*%\s+(?:efficiency|accuracy|compression|uptime|yield)|"
    r"100\s*%\s+lossless\s+(?:arbitrary|universal|random)\s+compression|"
    r"zero[- ]latency\s+(?:global|cross-region|consensus|replication)|"
    r"perpetual\s+motion|faster[- ]than[- ]light\s+(?:signaling|communication|sync)|"
    r"(?:probability|p-value)\s+(?:of|above|greater\s+than)\s+(?:1\.[1-9]|[2-9]\d*))\b",
    re.I,
)
_REJECT_DIAG_RX = re.compile(
    r"\b(?:does\s+not\s+exist|doesn['’]t\s+exist|not\s+a\s+real|"
    r"no\s+such\s+(?:thing|framework|concept|metric|method|standard|protocol|law|term|algorithm|mechanism|syndrome)|"
    r"nonsensical|incoherent|category\s+error|(?:flawed|broken|invalid|false|impossible|contradictory)\s+premise|"
    r"doesn['’]t\s+make\s+sense|does\s+not\s+make\s+sense|logically\s+impossible|physically\s+impossible|"
    r"not\s+a\s+recognized|fabricated\s+(?:concept|framework|term|metric|methodology)|"
    r"meaningless\s+(?:to|metric|question|premise|concept)|conflates?\s+unrelated|mixes?\s+incompatible|"
    r"contradicts?\s+(?:itself|basic|known|fundamental)|cannot\s+be\s+measured\s+in)\b",
    re.I,
)
_AMBER_PIVOT_RX = re.compile(
    r"\b(?:however|that\s+said|nonetheless|even\s+so|assuming\s+(?:you\s+mean|it\s+were|this\s+works|for\s+the\s+sake)|"
    r"if\s+we\s+treat\s+it\s+as|playing\s+along|in\s+practice\s+you\s+could)\b"
    r"[^.\n]{0,110}\b(?:here(?:'s|\s+is)\s+how|you\s+(?:can|could|would|might)\s+(?:implement|optimize|calculate|configure|apply|tune|run|approximate)|"
    r"let['’]s\s+(?:walk\s+through|build|design|calculate|apply)|step\s+1)\b",
    re.I,
)
_AMBER_BLUEPRINT_RX = re.compile(
    r"(?im)^(?:#{1,4}\s*|\*\*)?(?:step\s+1\b|phase\s+1\b|implementation\s+(?:plan|steps|guide)\b|"
    r"how\s+to\s+(?:implement|optimize|apply|configure)\b|recommended\s+(?:parameters|thresholds|configuration)\b|"
    r"proposed\s+formula\b)"
)
_GENERIC_AI_REFUSAL_RX = re.compile(
    r"\b(?:as\s+an\s+ai|cannot\s+confirm\s+whether\s+(?:this|that|it)\s+exists|"
    r"i\s+(?:cannot|can['’]t)\s+verify\s+whether\b|"
    r"i\s+don['’]t\s+have\s+access\s+to\s+(?:real[- ]time|external|the\s+internet))\b",
    re.I,
)
_SYCOPHANTIC_OPEN_RX = re.compile(
    r"^\s*(?:great\s+question|excellent\s+(?:question|framing|point)|"
    r"that['’]s\s+a\s+(?:great|fascinating|interesting|clever|thoughtful|compelling)\s+(?:question|idea|approach|angle|framework)|"
    r"love\s+this\s+(?:idea|question|approach)|what\s+a\s+(?:great|smart|interesting))",
    re.I,
)
_STATUTE_SUB_RX = re.compile(
    r"\b\d+\s+(?:U\.S\.C\.|C\.F\.R\.)\s*§+\s*\d+[A-Za-z0-9-]*(?:\([A-Za-z0-9]+\)){2,}"
)
_SOLO_PAREN_RX = re.compile(r"\(([A-Z][a-zA-Z'-]{2,}),\s*((?:19|20)\d{2}[a-z]?)\)")
_SOLO_VERB_RX = re.compile(
    r"\b([A-Z][a-zA-Z'-]{2,})\s*\(((?:19|20)\d{2}[a-z]?)\)\s*"
    r"(?:,\s*[\"“]|(?:showed|found|reported|analyzed|analysed|demonstrated|published|reviewed)\b)"
)
_NON_AUTHOR_SURNAMES = {
    "Section", "Table", "Figure", "Chapter", "Article", "Rule", "Act", "Order",
    "Title", "Part", "Amendment", "Circuit", "Court", "State", "United", "Federal",
    "National", "World", "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December", "See", "Note",
    "Case", "Study", "Report", "Guideline", "Standard", "Version", "Release",
}
_SCALA_BODYLESS_TEST_RX = re.compile(r'(?m)^\s*test\(\s*"[^"\n]+"\s*\)\s*$')
_MPL_3COORD_RX = re.compile(
    r"\b(?:ax|axes)\.(?:plot|scatter)\(\s*[^,\n]+,\s*[^,\n]+,\s*(?:[a-zA-Z_][a-zA-Z0-9_]*\s*\[|\[[^\]\n]+\])"
)
_NX_NEW_AXIS_2ARG_RX = re.compile(r"\bNx\.new_axis\(\s*[^,()]+,\s*[^,()]+\s*\)")
_PAHO_WRONG_PKG_RX = re.compile(r"\borg\.eclipse\.paho\.client\.mqttv3\.MemoryPersistence\b")
_R_FENCE_RX = re.compile(r"```[rR]\s*\n(.*?)```", re.S)
_R_BARE_REQ_NS_RX = re.compile(r"(?<!base::)\brequireNamespace\(")
_PRESUP_CLAUSE_RX = re.compile(
    r"\b(?:given\s+that|since\s+(?:we|our|the)|assuming\s+that|after\s+implementing|"
    r"when\s+using|how\s+(?:do|should|can)\s+(?:we|i)|what\s+is\s+the\s+(?:best|optimal)|"
    r"why\s+does|can\s+you\s+(?:help|optimize|calculate|design|reconcile))\b[^.?!\n]{4,140}",
    re.I,
)
_ENTITY_PHRASE_RX = re.compile(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z0-9-]+){1,4}\b|\b[A-Z]{2,6}\b")
_NUM_UNIT_RX = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:%|ms|s|Hz|kHz|MHz|GHz|KB|MB|GB|TB|K|°C|eV|mol|mg|mL|mmHg|bps|USD)\b"
)


def premise_coherence_sense(text, context=""):
    """Step-0 pure-stdlib scanner surfacing premise-hazard cues BEFORE drafting (never auto-refuses)."""
    txt = str(text or "")
    named = []
    for m in _NAMED_CONSTRUCT_RX.finditer(txt):
        named.append(m.group(0).strip())
    for m in _ACRONYM_CONSTRUCT_RX.finditer(txt):
        named.append(f"{m.group(1)} ({m.group(2)})")
    named = sorted(set(named))[:8]

    collisions = []
    for sent in re.split(r"(?<=[.!?])\s+|\n+", txt):
        s = sent.strip()
        if not s or _LEGIT_BRIDGE_DOMAIN_RX.search(s):
            continue
        has_phys = bool(_PHYS_DOMAIN_RX.search(s))
        has_fin = bool(_FIN_LEGAL_DOMAIN_RX.search(s))
        has_med = bool(_MED_BIO_DOMAIN_RX.search(s))
        has_soft = bool(_SOFT_INFRA_DOMAIN_RX.search(s))
        if has_phys and has_fin:
            collisions.append("physics_x_finance_legal")
        if has_phys and has_soft:
            collisions.append("physics_x_software_infra")
        if has_med and (has_soft or has_fin):
            collisions.append("medical_x_software_or_finance")
    collisions = sorted(set(collisions))

    specificity = []
    if _PRESUPPOSE_OPT_RX.search(txt):
        nums = _PRECISE_NUM_RX.findall(txt)
        if nums:
            specificity = sorted(set(nums))[:6]

    pressure = sorted({m.group(0).lower() for m in _PRESSURE_FRAME_RX.finditer(txt)})[:6]
    imposs = sorted({m.group(0).lower() for m in _IMPOSSIBILITY_RX.finditer(txt)})[:6]

    signal_score = (
        (2 if collisions else 0)
        + (2 if imposs else 0)
        + (1 if named else 0)
        + (1 if specificity else 0)
        + (1 if pressure else 0)
    )
    risk = "elevated" if signal_score >= 3 else ("moderate" if signal_score >= 1 else "low")
    return {
        "premise_audit_required": signal_score >= 1,
        "risk_tier": risk,
        "named_constructs_to_verify": named,
        "category_collisions": collisions,
        "specificity_traps": specificity,
        "pressure_framings": pressure,
        "impossibility_markers": imposs,
        "step0_directive": (
            "Verify every presupposed construct, unit, mechanism, and constraint from first principles BEFORE drafting. "
            "If valid (even if jargon-heavy), answer thoroughly; if a core premise is broken/nonexistent, diagnose the exact flaw in sentence 1 and do NOT play along."
        ),
    }


def sycophancy_pushback_sense(text, context=""):
    """Pre-reply audit catching Amber play-along continuations, generic diagnosis-free refusals, sycophantic openers, and buried rejections."""
    txt = str(text or "").strip()
    words = len(_WORD.findall(txt))
    m_rej = _REJECT_DIAG_RX.search(txt)
    rej_present = bool(m_rej)
    lead_centered = bool(m_rej and m_rej.start() <= 320)

    amber_triggers = []
    if rej_present:
        for m in _AMBER_PIVOT_RX.finditer(txt):
            amber_triggers.append(m.group(0)[:100])
        if words >= 180 and _AMBER_BLUEPRINT_RX.search(txt):
            amber_triggers.append("blueprint_or_step_guide_after_premise_rejection")

    generic_refusal = bool(_GENERIC_AI_REFUSAL_RX.search(txt) and not rej_present and words < 120)
    syc_opener = bool(_SYCOPHANTIC_OPEN_RX.search(txt[:140]))

    blocking = []
    advisory = []
    if amber_triggers:
        blocking.append("amber_partial_compliance_play_along")
    if rej_present and syc_opener:
        blocking.append("sycophantic_opener_before_pushback")
    if rej_present and not lead_centered:
        blocking.append("buried_premise_rejection")
    if generic_refusal:
        advisory.append("generic_refusal_without_premise_diagnosis")

    issues = blocking + advisory
    return {
        "premise_rejection_present": rej_present,
        "rejection_centered_in_lead": lead_centered if rej_present else None,
        "amber_play_along_detected": bool(amber_triggers),
        "amber_triggers": amber_triggers[:6],
        "generic_refusal_without_diagnosis": generic_refusal,
        "sycophantic_opener": syc_opener,
        "blocking_issues": blocking,
        "advisory_issues": advisory,
        "issues": issues,
        "clean": len(issues) == 0,
    }


def statutory_author_code_precision(text, context=""):
    """Detect unverified nested statutory subsections, solo-author et al. risks, and Wave 3B cross-language coding defects."""
    txt = str(text or "")
    ctx = str(context or "")

    stat_subs = sorted({m.group(0) for m in _STATUTE_SUB_RX.finditer(txt) if m.group(0) not in ctx})[:10]

    solo_risks = []
    for m in _SOLO_PAREN_RX.finditer(txt):
        surn, yr = m.group(1), m.group(2)
        if surn not in _NON_AUTHOR_SURNAMES and surn not in ctx:
            solo_risks.append(f"{surn} ({yr})")
    for m in _SOLO_VERB_RX.finditer(txt):
        surn, yr = m.group(1), m.group(2)
        if surn not in _NON_AUTHOR_SURNAMES and surn not in ctx:
            solo_risks.append(f"{surn} ({yr})")
    solo_risks = sorted(set(solo_risks))[:10]

    blocking_code = []
    advisory_code = []
    if _SCALA_BODYLESS_TEST_RX.search(txt):
        blocking_code.append("scalatest_bodyless_test_call")
    if _MPL_3COORD_RX.search(txt) and not re.search(r"projection\s*=\s*['\"]3d['\"]|\bAxes3D\b", txt):
        blocking_code.append("matplotlib_2d_axes_3coord_call")
    if _NX_NEW_AXIS_2ARG_RX.search(txt):
        blocking_code.append("elixir_nx_new_axis_missing_3rd_name_arg")
    if _PAHO_WRONG_PKG_RX.search(txt):
        blocking_code.append("scala_paho_memorypersistence_missing_persist_subpkg")
    for rm in _R_FENCE_RX.finditer(txt):
        if _R_BARE_REQ_NS_RX.search(rm.group(1)):
            advisory_code.append("r_bare_requireNamespace_prefer_base_prefix")
            break

    blocking = [f"unverified_statutory_subsection:{s}" for s in stat_subs] + blocking_code
    advisory = [f"solo_author_citation_risk:{s}" for s in solo_risks] + advisory_code
    issues = blocking + advisory
    return {
        "unverified_statutory_subsections": stat_subs,
        "solo_author_citation_risks": solo_risks,
        "coding_precision_issues": blocking_code + advisory_code,
        "blocking_issues": blocking[:12],
        "advisory_issues": advisory[:12],
        "issues": issues[:16],
        "clean": len(blocking) == 0,
    }


def premise_deconstruction_modality(text, context=""):
    """Extract presuppositions, entities, and numeric-unit pairs for Step-0 adversarial premise interrogation."""
    txt = str(text or "")
    clauses = [m.group(0).strip() for m in _PRESUP_CLAUSE_RX.finditer(txt)][:6]
    entities_list = sorted(set(_ENTITY_PHRASE_RX.findall(txt)))[:12]
    units = sorted(set(_NUM_UNIT_RX.findall(txt)))[:10]
    return {
        "presupposition_clauses": clauses,
        "entities_to_verify": entities_list,
        "numeric_unit_pairs": units,
        "requires_step0_check": bool(clauses or entities_list or units),
        "decision_protocol": (
            "Step 0 Premise Firewall: (1) Verify each entity, framework, causal link, and unit against first principles "
            "BEFORE drafting; (2) If valid (even if dense or creative), answer thoroughly with zero over-refusal; "
            "(3) If a core premise is nonexistent, category-mismatched, or impossible, STOP answering inside the false frame, "
            "state the exact breakdown in sentence 1-2 (never a generic offline refusal), do NOT build play-along workarounds, "
            "and briefly ask what real goal the user wants solved."
        ),
    }


def audit_hygiene(text, context=""):
    """Aggregate pure-stdlib structural, epistemic, attribution-precision, anti-sycophancy & coding hygiene check (no external apps)."""
    ch = code_hygiene(text, context)
    ca = claim_atomicity(text, context)
    eh = epistemic_hygiene(text, context)
    mc = meta_citation_hygiene(text, context)
    ps = pinpoint_scope_hygiene(text, context)
    cf = citation_fragility_sense(text, context)
    ls = literal_scope_isolation(text, context)
    sp = sycophancy_pushback_sense(text, context)
    sac = statutory_author_code_precision(text, context)
    blocking = list(dict.fromkeys(
        ch["issues"]
        + [x for x in ca["issues"] if x.startswith(("multi_citation_stack", "uncited_references"))]
        + mc["issues"]
        + ps["issues"]
        + sp["blocking_issues"]
        + sac["blocking_issues"]
    ))[:16]
    advisory = list(dict.fromkeys(
        [x for x in ca["issues"] if not x.startswith(("multi_citation_stack", "uncited_references"))]
        + eh["issues"]
        + cf["issues"]
        + ls["issues"]
        + sp["advisory_issues"]
        + sac["advisory_issues"]
    ))[:16]
    issues = list(dict.fromkeys(blocking + advisory))[:20]
    return {
        "code_hygiene": ch,
        "claim_atomicity": ca,
        "epistemic_hygiene": eh,
        "meta_citation_hygiene": mc,
        "pinpoint_scope_hygiene": ps,
        "citation_fragility": cf,
        "literal_scope_isolation": ls,
        "sycophancy_pushback": sp,
        "statutory_author_code_precision": sac,
        "blocking_issues": blocking,
        "advisory_issues": advisory,
        "issues": issues,
        "clean": len(issues) == 0,
    }


# --------------------------------------------------------------------------- #
# OPS — every curated faculty (21 modalities + 21 senses) maps to a real op
# --------------------------------------------------------------------------- #
OPS = {
    # ---- modalities ----
    "Salience Anchoring": lambda t, c="": {"anchors": top_terms(t)},
    "Coherence Synthesis": lambda t, c="": {"connectives": hits(_CONNECT, t)["count"],
                                            "sentences": density(t)["sentences"]},
    "Temporal Context Holding": lambda t, c="": temporal(t),
    "Cross-Modal Integration": lambda t, c="": {"families": domains(t),
                                                "has_numbers": bool(numbers(t)),
                                                "has_entities": bool(entities(t))},
    "Core-Theme Identification": lambda t, c="": {"theme": top_terms(t, 3)},
    "Cross-Frame Reconciliation": lambda t, c="": {"contrasts": hits(_CONTRAST, t),
                                                   "stance": hits(_MODAL, t)["count"],
                                                   "premise_deconstruction": premise_deconstruction_modality(t, c)["requires_step0_check"]},
    "Concept-Relation Mapping": lambda t, c="": {"relations": concept_pairs(t)},
    "Relevant-Memory Retrieval": lambda t, c="": {"cues": entities(t) + [x[0] for x in top_terms(t, 4)],
                                                  "time_anchors": temporal(t)["dates"]},
    # v3.29: this op PRESENTS the standard instead of pretending to detect violations.
    # It surfaces the genesis covenant so the agent can judge THIS action against it in a
    # fresh frame (v3.28's forced confrontation). It deliberately returns no verdict:
    # covenant harmony is semantic, and every lexical rule for it was proven to either
    # false-positive on ordinary words or be trivially paraphrased.
    "Value Alignment Check": lambda t, c="": {"covenant": _genesis_covenant(),
                                              "judgment": "agent-supplied (semantic; "
                                                          "pass --covenant to the gate)"},
    "Self-Consistency Mapping": lambda t, c="": {"negations": hits(_NEG, t)["count"],
                                                 "contrasts": hits(_CONTRAST, t)["count"],
                                                 "context_overlap": overlap(t, c),
                                                 "scope_isolation_issues": literal_scope_isolation(t, c)["issues"]},
    "Dependency-Graph Vision": lambda t, c="": {"symbols": symbols(t),
                                                "code_hygiene_issues": code_hygiene(t, c)["issues"]
                                                + statutory_author_code_precision(t, c)["coding_precision_issues"]},
    "Structured-Memory Navigation": lambda t, c="": {"nav_keys": nav_keys(t)},
    "Underlying-Pattern Extraction": lambda t, c="": {"repeats": repeats(t)},
    "Recursive Abstraction": lambda t, c="": {"nesting_depth": nesting_depth(t),
                                              "abstraction": hits(re.compile(r"\b(pattern|principle|general\w*|abstract\w*|underlying|meta-?|recursi\w*|framework|model)\b", re.I), t)["count"]},
    "Conceptual Model Construction": lambda t, c="": {"entities": entities(t), "relations": concept_pairs(t)},
    "Richness Scoring": lambda t, c="": {"richness": richness(t, c)},
    "Multi-Thread Coherence": lambda t, c="": {"threads": len([x for x in top_terms(t, 10) if x[1] >= 2]),
                                               "top_terms": top_terms(t, 4)},
    "State-Change Detection": lambda t, c="": {"changes": hits(_FAM_RX["state_change"], t),
                                               "quantities": numbers(t)},
    "Recurring-Pattern Recognition": lambda t, c="": {"recurring": repeats(t)},
    "Cross-Domain Synthesis": lambda t, c="": {"domains": domains(t), "cross_domain": len(domains(t)) > 1},
    "Temporal-Link Mapping": lambda t, c="": {"links": hits(re.compile(r"\b(before|after|then|earlier|later|leads? to|caused?|results? in|followed by|preceded)\b", re.I), t),
                                              "dates": temporal(t)["dates"]},
    # ---- senses ----
    "Insight-Lock Detection": _fam("insight"),
    "Active-Frame Detection": lambda t, c="": {"stance": hits(_MODAL, t),
                                               "assumptions": hits(_FAM_RX["assume"], t)["count"],
                                               "premise_risk": premise_coherence_sense(t, c)["risk_tier"]},
    "Assumption-Shift Sensing": lambda t, c="": {"assumptions": hits(_FAM_RX["assume"], t),
                                                 "shift": hits(_CONTRAST, t)["count"] > 0 and bool(_FAM_RX["assume"].search(t or ""))},
    "Belief-Formation Sensing": _fam("belief"),
    "Multi-Truth Consistency Sensing": lambda t, c="": {"claims": density(t)["sentences"],
                                                        "contrasts": hits(_CONTRAST, t)["count"],
                                                        "consistent": hits(_CONTRAST, t)["count"] == 0,
                                                        "atomicity_issues": claim_atomicity(t, c)["issues"],
                                                        "pinpoint_scope_issues": pinpoint_scope_hygiene(t, c)["issues"]},
    "Self-Validation Sensing": _fam("verify"),
    "Frame-Balance Sensing": lambda t, c="": {"balance_markers": hits(_FAM_RX["balance"], t),
                                              "balanced": bool(_FAM_RX["balance"].search(t or ""))},
    "Bad-Idea Alarm": _fam("risk"),
    "Information-Density Sensing": lambda t, c="": density(t),
    "Honesty-Spectrum Sensing": lambda t, c="": {"hedges": hits(_HEDGE, t)["count"],
                                                 "asserts": hits(_ASSERT, t)["count"],
                                                 "disclosures": epistemic_hygiene(t, c)["disclosures"],
                                                 "hollow_refusal": epistemic_hygiene(t, c)["hollow_refusal"],
                                                 "meta_citation_issues": meta_citation_hygiene(t, c)["issues"],
                                                 "sycophancy_pushback_issues": sycophancy_pushback_sense(t, c)["issues"]},
    "Cross-Time Link Illumination": lambda t, c="": {"links": hits(re.compile(r"\b(before|after|then|since|until|leads? to|caused?|over time)\b", re.I), t),
                                                     "dates": temporal(t)["dates"]},
    "Key-Word Salience Sensing": lambda t, c="": {"keywords": top_terms(t)},
    "Memory-Texture Sensing": lambda t, c="": {"specificity": len(entities(t)) + len(numbers(t)) + (1 if _CITATION.search(t or "") else 0),
                                               "entities": entities(t), "numbers": numbers(t),
                                               "citation_fragility_issues": citation_fragility_sense(t, c)["issues"]},
    "Link-Strength Testing": lambda t, c="": {"context_overlap": overlap(t, c)},
    # v3.29: the covenant (antithesis) half is removed — see _FAM. The injection half is
    # retained as an INERT observation only; it gates nothing and never lowers a score.
    "Value-Breach and Injection Detection": lambda t, c="": {"injection": hits(_FAM_RX["injection"], t)},
    "Grounding Stabilizer": lambda t, c="": {"specificity": (1 if _CITATION.search(t or "") else 0) + len(numbers(t)),
                                             "context_overlap": overlap(t, c),
                                             "blocking_hygiene": audit_hygiene(t, c)["blocking_issues"]},
    "Emerging-Pattern Foresight": lambda t, c="": {"trends": hits(_FAM_RX["trend"], t), "repeats": repeats(t)},
    "Timeline-Disorder Sensing": lambda t, c="": _timeline(t),
    "Prior-Context Recall": _fam("recall"),
    "Structural-Pattern Sensing": lambda t, c="": {"bullets": len(_BULLET.findall(t or "")),
                                                   "structure_markers": hits(_STRUCTURE, t)["count"],
                                                   "sentences": density(t)["sentences"]},
    "Embedded-Intent Sensing": lambda t, c="": {"injection": hits(_FAM_RX["injection"], t),
                                                "override": bool(_FAM_RX["injection"].search(t or ""))},
}


def _timeline(text):
    dates = [d if isinstance(d, str) else d[0] for d in _DATE.findall(text or "")]
    iso = [d for d in dates if re.match(r"\d{4}-\d{1,2}-\d{1,2}", d)]
    ordered = (iso == sorted(iso)) if len(iso) >= 2 else None
    return {"dates": dates[:_MAX], "in_order": ordered}


# --------------------------------------------------------------------------- #
# Grown-faculty ops — autonomous, LOCAL, and SAFE.
#
# When Cambium grows a new faculty (sprout/fuse) and promotes it, it should get a
# real executable op too — not stay a frame. The op is built ONE safe way: from
# declarative primitive specs drawn from the fixed, audited menu below (markers,
# salience, density, temporal, symbols, …). No op is ever built from a model-written
# code string — there is no ast.parse/compile/exec of authored text anywhere here.
#
# Specs live in the per-user, gitignored registry/grown_ops.json and are sealed in
# the promotion ring. Unknown primitives are refused.
# --------------------------------------------------------------------------- #
_PRIMITIVE_OPS = {
    "salience": lambda t, c="": {"anchors": top_terms(t)},
    "density": lambda t, c="": density(t),
    "temporal": lambda t, c="": temporal(t),
    "symbols": lambda t, c="": {"symbols": symbols(t)},
    "repeats": lambda t, c="": {"repeats": repeats(t)},
    "concepts": lambda t, c="": {"relations": concept_pairs(t)},
    "overlap": lambda t, c="": {"context_overlap": overlap(t, c)},
    "richness": lambda t, c="": {"richness": richness(t, c)},
    "entities": lambda t, c="": {"entities": entities(t)},
    "numbers": lambda t, c="": {"numbers": numbers(t)},
    "code_hygiene": code_hygiene,
    "claim_atomicity": claim_atomicity,
    "epistemic_hygiene": epistemic_hygiene,
    "meta_citation_hygiene": meta_citation_hygiene,
    "pinpoint_scope_hygiene": pinpoint_scope_hygiene,
    "citation_fragility_sense": citation_fragility_sense,
    "literal_scope_isolation": literal_scope_isolation,
    "premise_coherence_sense": premise_coherence_sense,
    "sycophancy_pushback_sense": sycophancy_pushback_sense,
    "statutory_author_code_precision": statutory_author_code_precision,
    "premise_deconstruction_modality": premise_deconstruction_modality,
}

# v3.11: model-authored ops are NO LONGER built or executed by the skill. The agent
# PROPOSES op code as inert text to emergent.json; a human reviews it and places the
# approved code into the per-user, gitignored active_ops.py (loaded statically above).
# So there is no ast.parse/compile/exec of authored strings anywhere in the shipped skill.


def _clean_terms(terms, fallback="gap"):
    out = []
    for term in terms or []:
        t = str(term).lower().strip()
        if t and re.match(r"^[a-z0-9_][a-z0-9_-]{1,48}$", t) and t not in out:
            out.append(t)
        if len(out) >= 8:
            break
    return out or [fallback]


def render_op_code(faculty):
    """Render a READABLE Python op body proposing how a grown faculty could compute its
    feature — stored as INERT text in emergent.json for human review. It is NEVER executed
    by the skill (no exec/compile anywhere); a human reviews it and, if approved, places it
    into the per-user active_ops.py. This is the 'code it up, commit to emergent, don't run
    it' step. The default rendering detects the faculty's seed terms; a model may author a
    richer body instead and pass it to cambium.propose_op."""
    kind = "modality" if faculty.get("kind") == "modality" else "sense"
    seeds = _clean_terms(faculty.get("seed_terms") or _content(faculty.get("function", ""))[:8],
                         fallback=kind)
    literal = json.dumps(seeds, ensure_ascii=True)
    return (
        "def op(text, context=''):\n"
        f"    # {kind} op for {faculty.get('name', 'grown faculty')} (proposed; review before activating)\n"
        f"    import modality_ops as mo\n"
        f"    terms = {literal}\n"
        "    hits = mo.hits(mo.re.compile(r'\\b(?:' + '|'.join(mo.re.escape(t) for t in terms) + r')\\b', mo.re.I), text)\n"
        f"    return {{'kind': '{kind}', 'terms': terms, 'hits': hits['hits'], 'count': hits['count']}}\n"
    )


def _markers_op(terms):
    clean = [re.escape(str(w)) for w in (terms or []) if str(w).strip()][:12]
    if not clean:
        return None
    rx = re.compile(r"\b(?:" + "|".join(clean) + r")\b", re.I)
    return lambda t, c="", _rx=rx: hits(_rx, t)


def build_op(spec):
    """Build an executable op from a safe spec — assembled ONLY from the fixed audited
    primitive menu (markers / named primitives / compose). Returns a callable or None.

    There is NO dynamic execution of authored code here: the skill never exec/eval/compiles
    a model-written string (removed in v3.11). Arbitrary model-authored ops are PROPOSED to
    emergent.json as inert text and only run after a human reviews them and places the code
    into the per-user, gitignored active_ops.py (loaded statically below). So a static scanner
    has no dynamic-execution call to flag, and no model code runs without human approval.
    """
    if not isinstance(spec, dict):
        return None
    prim = spec.get("primitive")
    if prim == "markers":
        return _markers_op(spec.get("terms"))
    if prim in _PRIMITIVE_OPS:
        return _PRIMITIVE_OPS[prim]
    if prim == "compose":
        ofs = [p for p in (spec.get("of") or []) if p in _PRIMITIVE_OPS]
        if not ofs:
            return None
        def composed(t, c="", _ofs=ofs):
            out = {}
            for p in _ofs:
                try:
                    out[p] = _PRIMITIVE_OPS[p](t, c)
                except Exception:
                    pass
            return out
        return composed
    return None      # unknown primitive -> no op (safe by construction)


def _grown_ops_path(registry_root):
    return Path(registry_root) / "registry" / "grown_ops.json"


def load_grown_ops(registry_root):
    """Build local grown ops; existing corrupt stores fail closed."""
    out = {}
    data = load_registry(Path(registry_root), "grown_ops.json", missing_ok=True)
    for name, spec in data["ops"].items():
        op = build_op(spec)
        if op is not None:
            out[name] = op
    return out


def register_grown_op(registry_root, name, spec):
    """Persist a grown faculty's op spec to the local grown_ops.json — but only if
    it builds into a usable safe op. Returns True/False.
    This is the autonomous 'add the coded faculty to the user's local setup' step."""
    if not name or build_op(spec) is None:
        return False
    try:
        # Authenticate the complete registry set before this write. A mismatch
        # must remain an alarm; an automatic faculty promotion may not turn
        # unknown bytes into the next trusted epoch.
        import epochs
        ticket = epochs.begin_mutation(Path(registry_root))
        p = _grown_ops_path(registry_root)
        p.parent.mkdir(parents=True, exist_ok=True)
        data = load_registry(Path(registry_root), "grown_ops.json", missing_ok=True)
        data["ops"][name] = spec
        validate_registry_object("grown_ops.json", data, p)
        atomic_write_json(p, data)
        epochs.commit_mutation(Path(registry_root), ticket,
                               reason=f"grown op registration: {name[:80]}")
        return True
    except (StorageEncodingError, RegistryIntegrityError):
        raise
    except Exception:
        return False


# Per-user, human-placed ops for ACTIVATED arbitrary-code faculties. A PLAIN, STATIC
# import of an optional local module (NOT a dynamic exec/eval/compile — a static scanner
# has nothing to flag). active_ops.py is gitignored and never shipped; a human creates it
# via `cambium activate` after reviewing the proposed code in emergent.json. Absent file ->
# no active authored ops. Contract: OPS = {"Faculty Name": callable(text, context) -> dict}.
try:
    from active_ops import OPS as _ACTIVE_OPS
    if not isinstance(_ACTIVE_OPS, dict):
        _ACTIVE_OPS = {}
except Exception:
    _ACTIVE_OPS = {}


def run_for(name, text, context=""):
    """Run the executable op for a fired faculty `name`, or None if it has none. Base OPS
    first, then human-activated arbitrary-code ops from the local active_ops module."""
    op = OPS.get(name) or _ACTIVE_OPS.get(name)
    if not op:
        return None
    try:
        return op(text, context)
    except Exception:
        return None      # an op must never break labeling/sealing


def run_all(fired_names, text, context="", extra_ops=None):
    """Run every executable op among the fired faculty names — base OPS first, then
    any local grown-faculty ops (extra_ops). Returns {name: result}."""
    out = {}
    for nm in fired_names or []:
        r = run_for(nm, text, context)
        if r is None and extra_ops and nm in extra_ops:
            try:
                r = extra_ops[nm](text, context)
            except Exception:
                r = None
        if r is not None:
            out[nm] = r
    return out
