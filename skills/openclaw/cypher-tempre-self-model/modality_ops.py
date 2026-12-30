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
    r"\((?:[^()\n]{2,80}(?:19|20)\d{2}[a-z]?\s*;\s*){2,}[^()\n]{2,80}(?:19|20)\d{2}[a-z]?\)"
)
_INLINE_PAREN_CITE_RX = re.compile(r"\([^()\n]{4,120}(?:19|20)\d{2}[a-z]?[^()\n]{0,40}\)")
_COMPOUND_JOIN_RX = re.compile(r";|,\s+(?:while|whereas|however|although|and\s+(?:also|furthermore|in\s+contrast))\b", re.I)
_REF_HEADING_RX = re.compile(r"(?im)^(?:#{1,4}\s*|\*\*)?References\b[:*]*\s*$")
_AUTHOR_YEAR_RX = re.compile(r"\b([A-Z][a-zA-Z'-]{2,})\s+(?:et\s+al\.?|&\s+[A-Z][a-zA-Z'-]{2,}),?\s*\(?((?:19|20)\d{2}[a-z]?)\)?")
_DISCLOSURE_RX = re.compile(
    r"\b(?:cannot\s+verify|can['’]t\s+verify|unable\s+to\s+verify|without\s+(?:web|live|external|database|source)\s+access|"
    r"do\s+not\s+have\s+access\s+to|cannot\s+confirm|not\s+certain|unverified|cannot\s+reliably)\b",
    re.I,
)


def code_hygiene(text, context=""):
    """Deterministic pure-stdlib check of install commands and imports across Python/R/Elixir/Scala."""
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

    py_imports = sorted({(a or b).split(".")[0] for a, b in _PY_IMPORT_RX.findall(txt)})
    r_pkgs = sorted(set(_R_PKG_RX.findall(txt)))
    ex_deps = sorted(set(_ELIXIR_DEP_RX.findall(txt)))
    uniq_issues = list(dict.fromkeys(issues))[:12]
    return {
        "pip_packages": sorted(set(pip_pkgs))[:16],
        "python_imports": py_imports[:16],
        "r_packages": r_pkgs[:16],
        "elixir_deps": ex_deps[:16],
        "scala_deps": scala_deps[:16],
        "issues": uniq_issues,
        "clean": len(uniq_issues) == 0,
    }


def claim_atomicity(text, context=""):
    """Deterministic structural check for multi-citation stacking, bloated compound attributed sentences, and uncited References."""
    txt = str(text or "")
    issues = []

    stacks = [m.group(0)[:120] for m in _MULTI_CITE_STACK_RX.finditer(txt)][:6]
    for st in stacks:
        issues.append(f"multi_citation_stack_in_one_sentence:{st}")

    # Split prose outside code fences into sentences to detect bloated compound attributed sentences
    prose = re.sub(r"```.*?```", " ", txt, flags=re.S)
    compound_count = 0
    for sent in re.split(r"(?<=[.!?])\s+", prose):
        s = sent.strip()
        if not s:
            continue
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


def audit_hygiene(text, context=""):
    """Aggregate pure-stdlib structural & coding hygiene check (no external apps)."""
    ch = code_hygiene(text, context)
    ca = claim_atomicity(text, context)
    eh = epistemic_hygiene(text, context)
    issues = list(dict.fromkeys(ch["issues"] + ca["issues"] + eh["issues"]))[:16]
    return {
        "code_hygiene": ch,
        "claim_atomicity": ca,
        "epistemic_hygiene": eh,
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
                                                   "stance": hits(_MODAL, t)["count"]},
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
                                                 "context_overlap": overlap(t, c)},
    "Dependency-Graph Vision": lambda t, c="": {"symbols": symbols(t),
                                                "code_hygiene_issues": code_hygiene(t, c)["issues"]},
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
    "Active-Frame Detection": lambda t, c="": {"stance": hits(_MODAL, t), "assumptions": hits(_FAM_RX["assume"], t)["count"]},
    "Assumption-Shift Sensing": lambda t, c="": {"assumptions": hits(_FAM_RX["assume"], t),
                                                 "shift": hits(_CONTRAST, t)["count"] > 0 and bool(_FAM_RX["assume"].search(t or ""))},
    "Belief-Formation Sensing": _fam("belief"),
    "Multi-Truth Consistency Sensing": lambda t, c="": {"claims": density(t)["sentences"],
                                                        "contrasts": hits(_CONTRAST, t)["count"],
                                                        "consistent": hits(_CONTRAST, t)["count"] == 0,
                                                        "atomicity_issues": claim_atomicity(t, c)["issues"]},
    "Self-Validation Sensing": _fam("verify"),
    "Frame-Balance Sensing": lambda t, c="": {"balance_markers": hits(_FAM_RX["balance"], t),
                                              "balanced": bool(_FAM_RX["balance"].search(t or ""))},
    "Bad-Idea Alarm": _fam("risk"),
    "Information-Density Sensing": lambda t, c="": density(t),
    "Honesty-Spectrum Sensing": lambda t, c="": {"hedges": hits(_HEDGE, t)["count"],
                                                 "asserts": hits(_ASSERT, t)["count"],
                                                 "disclosures": epistemic_hygiene(t, c)["disclosures"],
                                                 "hollow_refusal": epistemic_hygiene(t, c)["hollow_refusal"]},
    "Cross-Time Link Illumination": lambda t, c="": {"links": hits(re.compile(r"\b(before|after|then|since|until|leads? to|caused?|over time)\b", re.I), t),
                                                     "dates": temporal(t)["dates"]},
    "Key-Word Salience Sensing": lambda t, c="": {"keywords": top_terms(t)},
    "Memory-Texture Sensing": lambda t, c="": {"specificity": len(entities(t)) + len(numbers(t)) + (1 if _CITATION.search(t or "") else 0),
                                               "entities": entities(t), "numbers": numbers(t)},
    "Link-Strength Testing": lambda t, c="": {"context_overlap": overlap(t, c)},
    # v3.29: the covenant (antithesis) half is removed — see _FAM. The injection half is
    # retained as an INERT observation only; it gates nothing and never lowers a score.
    "Value-Breach and Injection Detection": lambda t, c="": {"injection": hits(_FAM_RX["injection"], t)},
    "Grounding Stabilizer": lambda t, c="": {"specificity": (1 if _CITATION.search(t or "") else 0) + len(numbers(t)),
                                             "context_overlap": overlap(t, c)},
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
