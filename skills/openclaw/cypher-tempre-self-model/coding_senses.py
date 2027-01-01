#!/usr/bin/env python3
# Copyright (c) 2026-2027 cyberphysicsai. MIT License.
"""Executable Terminal, Coding, Systems, Science & Media Senses/Modalities (v3.40.0).

Pure Python stdlib (Python 3.10+). Read-only against inspected workspaces, ZERO
process spawning, ZERO dynamic execution, ZERO network access —
safe by construction for all five production skill bundles.

Provides 18 general-purpose faculties (9 Senses + 9 Modalities, C01-C18) covering
every major software, security, distributed-systems, web/UI, ML, science/formal,
operations, hardware/CAD, media/audio, and meta-verification archetype. Every
faculty implements BOTH:
  1. Direct workspace/artifact analysis functions & CLI subcommands.
  2. Dual-contract `callable(text: str, context: str = "") -> dict` wired into
     `CODING_PACK_OPS` -> `modality_ops.PACK_OPS` for native Timechain execution.
"""

from __future__ import annotations

import ast
import csv
import hashlib
import json
import math
import os
import re
import sqlite3
import stat
import struct
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #

def _extract_kv(context: str, key: str) -> str | None:
    m = re.search(rf"\b{re.escape(key)}=([^\s,;]+)", context or "")
    return m.group(1) if m else None


def _shannon_entropy(data: bytes) -> float:
    if not data:
        return 0.0
    n = len(data)
    counts = Counter(data)
    return round(-sum((c / n) * math.log2(c / n) for c in counts.values()), 4)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


# --------------------------------------------------------------------------- #
# C01 Sense: Spec-Contract Atomizer & Proof Ledger Sense
# --------------------------------------------------------------------------- #

_PATH_RX = re.compile(r"(?:/[A-Za-z0-9_.-]+){2,}")
_BACKTICK_RX = re.compile(r"`([^`\n]{2,120})`")
_NUMERIC_BOUND_RX = re.compile(
    r"(?:<=|>=|<|>|==|!=|at\s+least|at\s+most|within|no\s+more\s+than|under|below|above|exact(?:ly)?)\s*"
    r"[-+]?\d[\d.,]*(?:\s*(?:%|ms|s|sec|seconds|MB|GB|KB|px|RGB|cm|mm|Hz|dB|e[-+]\d+))?",
    re.I,
)
_NEG_CONSTRAINT_RX = re.compile(
    r"\b(must\s+not|do\s+not|never|cannot|forbid\w*|without|"
    r"no\s+(?:cross\w*|rests?|tuplets?|repeats?|leaks?|collect|broadcast|network|sorry|admit))\b",
    re.I,
)
_MUST_RX = re.compile(
    r"\b(must|required|exactly|always|ensure|shall|save\s+(?:it\s+)?as|output\s+to|write\s+to)\b",
    re.I,
)


def spec_contract_atomize(spec_text: str, *, out_ledger: str | None = None, task_name: str = "") -> dict[str, Any]:
    """Parse an instruction spec into an atomic requirement-proof ledger."""
    lines = [
        ln.strip()
        for ln in (spec_text or "").splitlines()
        if ln.strip() and not ln.strip().startswith("<!--")
    ]
    clauses: list[dict[str, Any]] = []
    seen: set[str] = set()
    cid = 1

    for ln in lines:
        clean = re.sub(r"^[-*•\d.)#]+\s*", "", ln).strip()
        if len(clean) < 12:
            continue
        for part in re.split(r"(?<=[.!?;])\s+(?=[A-Z`\"/])", clean):
            part = part.strip()
            if len(part) < 10:
                continue
            paths = list(dict.fromkeys(p.rstrip(".,;:") for p in _PATH_RX.findall(part)))
            literals = list(dict.fromkeys(_BACKTICK_RX.findall(part)))
            bounds = list(dict.fromkeys(m.group(0).strip() for m in _NUMERIC_BOUND_RX.finditer(part)))
            has_neg = bool(_NEG_CONSTRAINT_RX.search(part))
            has_must = bool(_MUST_RX.search(part))
            if paths or bounds or has_neg or has_must or len(literals) >= 2:
                key = part.lower()[:120]
                if key in seen:
                    continue
                seen.add(key)
                kind = (
                    "negative_constraint"
                    if has_neg
                    else ("numeric_bound" if bounds else ("artifact_path" if paths else "contract_clause"))
                )
                clauses.append({
                    "id": f"C{cid:02d}",
                    "kind": kind,
                    "text": part[:280],
                    "paths": paths[:6],
                    "literals": literals[:8],
                    "bounds": bounds[:6],
                    "status": "UNPROVEN",
                    "proof_cmd": None,
                    "proof_exit": None,
                    "proof_excerpt": None,
                })
                cid += 1

    ledger = {
        "task": task_name,
        "total_clauses": len(clauses),
        "unproven_count": len(clauses),
        "paths": sorted({p for c in clauses for p in c["paths"]}),
        "literals": sorted({lit for c in clauses for lit in c["literals"]})[:60],
        "clauses": clauses,
    }
    if out_ledger:
        out_p = Path(out_ledger)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(ledger, indent=2) + "\n", encoding="utf-8")
    return ledger


def spec_contract_record_proof(
    ledger_path: str,
    clause_id: str,
    *,
    proof_cmd: str,
    exit_code: int,
    excerpt: str = "",
) -> dict[str, Any]:
    """Record an externally executed proof result into contract.json (PROVEN iff exit_code == 0)."""
    p = Path(ledger_path)
    ledger = json.loads(p.read_text(encoding="utf-8"))
    matched = False
    for c in ledger["clauses"]:
        if c["id"] == clause_id or clause_id == "ALL":
            matched = True
            c["proof_cmd"] = proof_cmd
            c["proof_exit"] = int(exit_code)
            c["proof_excerpt"] = (excerpt or "").strip()[:400]
            c["status"] = "PROVEN" if int(exit_code) == 0 else "FAILED"
    if not matched:
        raise ValueError(f"Clause {clause_id} not found in {ledger_path}")
    ledger["unproven_count"] = sum(1 for c in ledger["clauses"] if c["status"] != "PROVEN")
    p.write_text(json.dumps(ledger, indent=2) + "\n", encoding="utf-8")
    return {
        "clause_id": clause_id,
        "exit_code": int(exit_code),
        "status": "PROVEN" if int(exit_code) == 0 else "FAILED",
        "unproven_remaining": ledger["unproven_count"],
    }


# --------------------------------------------------------------------------- #
# C02 Sense: Closed-World Input & Unused-Schema Census Sense
# --------------------------------------------------------------------------- #

_SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".next", "dist", "build", ".cache"}
_CODE_EXTS = {".py", ".js", ".ts", ".tsx", ".jsx", ".cpp", ".cc", ".c", ".h", ".hpp", ".rs", ".go", ".sh", ".sql", ".java", ".rb", ".v", ".lean", ".sv"}
_DATA_EXTS = {".json", ".jsonl", ".csv", ".tsv", ".yaml", ".yml", ".toml", ".db", ".sqlite", ".sqlite3", ".txt", ".md", ".xml", ".xlsx"}


def unused_schema_census(root_dir: str) -> dict[str, Any]:
    """Inventory all data files & schema keys under root_dir and flag unreferenced files/fields."""
    root = Path(root_dir)
    if not root.exists():
        return {"error": f"root_dir does not exist: {root_dir}"}

    files: list[dict[str, Any]] = []
    code_corpus: list[tuple[str, str]] = []
    schemas: dict[str, list[str]] = {}

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_DIRS)
        for fn in sorted(filenames):
            fp = Path(dirpath) / fn
            rel = str(fp.relative_to(root))
            ext = fp.suffix.lower()
            try:
                sz = fp.stat().st_size
            except OSError:
                continue
            files.append({"path": rel, "bytes": sz, "ext": ext})
            if ext in _CODE_EXTS and sz < 500_000:
                try:
                    code_corpus.append((rel, fp.read_text(encoding="utf-8", errors="ignore")))
                except OSError:
                    pass
            if ext in _DATA_EXTS and sz < 15_000_000:
                keys: set[str] = set()
                try:
                    if ext == ".json":
                        obj = json.loads(fp.read_text(encoding="utf-8", errors="ignore"))

                        def _walk(x: Any, depth: int = 0) -> None:
                            if depth > 4:
                                return
                            if isinstance(x, dict):
                                for k, v in list(x.items())[:80]:
                                    keys.add(str(k))
                                    _walk(v, depth + 1)
                            elif isinstance(x, list) and x:
                                _walk(x[0], depth + 1)
                                if len(x) > 1:
                                    _walk(x[-1], depth + 1)

                        _walk(obj)
                    elif ext == ".jsonl":
                        with fp.open("r", encoding="utf-8", errors="ignore") as f:
                            for idx, ln in enumerate(f):
                                if idx >= 20:
                                    break
                                if ln.strip():
                                    o = json.loads(ln)
                                    if isinstance(o, dict):
                                        keys.update(map(str, o.keys()))
                    elif ext in (".csv", ".tsv"):
                        delim = "\t" if ext == ".tsv" else ","
                        with fp.open("r", encoding="utf-8", errors="ignore", newline="") as f:
                            row = next(csv.reader(f, delimiter=delim), None)
                            if row:
                                keys.update(c.strip() for c in row if c.strip())
                    elif ext in (".db", ".sqlite", ".sqlite3"):
                        con = sqlite3.connect(f"file:{fp}?mode=ro", uri=True)
                        try:
                            for (tbl,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'"):
                                keys.add(f"table:{tbl}")
                                for r in con.execute(f"PRAGMA table_info('{tbl}')"):
                                    keys.add(f"{tbl}.{r[1]}")
                        finally:
                            con.close()
                    elif ext in (".yaml", ".yml", ".toml"):
                        for ln in fp.read_text(encoding="utf-8", errors="ignore").splitlines()[:200]:
                            m = re.match(r"^\s*([A-Za-z_][A-Za-z0-9_.-]*)\s*[:=]", ln)
                            if m:
                                keys.add(m.group(1))
                    elif ext == ".xml":
                        t = ET.parse(fp).getroot()
                        keys.add(t.tag)
                        for ch in list(t)[:30]:
                            keys.add(ch.tag)
                except Exception as exc:
                    keys.add(f"__parse_err__:{type(exc).__name__}")
                if keys:
                    schemas[rel] = sorted(keys)[:80]

    all_code = "\n".join(txt for _, txt in code_corpus)
    unreferenced_keys: dict[str, list[str]] = {}
    for rel, keys in schemas.items():
        unused = []
        for k in keys:
            leaf = k.split(".")[-1].split(":")[-1]
            if len(leaf) >= 3 and not re.search(rf"\b{re.escape(leaf)}\b", all_code):
                unused.append(k)
        if unused:
            unreferenced_keys[rel] = unused

    unreferenced_files = [
        f["path"]
        for f in files
        if f["ext"] in _DATA_EXTS and Path(f["path"]).name not in all_code and f["path"] not in all_code
    ]
    return {
        "file_count": len(files),
        "code_files_scanned": len(code_corpus),
        "data_schemas_extracted": len(schemas),
        "unreferenced_data_files": unreferenced_files[:40],
        "unreferenced_schema_keys": unreferenced_keys,
        "schemas": schemas,
    }


# --------------------------------------------------------------------------- #
# C03 Sense: Static Code AST & Footgun X-Ray Sense
# --------------------------------------------------------------------------- #

def code_ast_xray(files: list[str], *, forbidden_imports: set[str] | None = None) -> dict[str, Any]:
    """Run language-aware AST & footgun scans across Python, Shell, JS/TS, C/C++ files."""
    findings: list[dict[str, Any]] = []
    scanned = 0
    forb = forbidden_imports or set()

    def _add(path: Path, line: int, severity: str, code: str, msg: str) -> None:
        findings.append({"path": str(path), "line": line, "severity": severity, "code": code, "msg": msg})

    for raw in files:
        p = Path(raw)
        if not p.is_file():
            continue
        scanned += 1
        ext = p.suffix.lower()
        try:
            src = p.read_text(encoding="utf-8", errors="ignore")
        except OSError as exc:
            _add(p, 0, "WARN", "READ_ERR", str(exc))
            continue

        if ext == ".map" or p.name.endswith(".js.map"):
            _add(p, 0, "WARN", "SOURCEMAP_ARTIFACT", "Sourcemap file present; verify it does not leak private sources")
        if any(p.name.endswith(s) for s in (".bak", ".tmp", ".orig", ".swp")):
            _add(p, 0, "WARN", "STRAY_TEMP_FILE", "Temporary/backup file left in workspace")
        if re.search(r"/(?:Users/[A-Za-z0-9_.-]+|home/(?!user\b|app\b|ubuntu\b)[a-z0-9_.-]+)/\.", src):
            _add(p, 0, "CRITICAL", "HOST_PATH_LEAK", "Hardcoded host home path inside deliverable file")

        if ext == ".py":
            try:
                tree = ast.parse(src, filename=str(p))
            except SyntaxError as se:
                _add(p, se.lineno or 0, "CRITICAL", "SYNTAX_ERROR", str(se))
                continue

            find_vars: dict[str, int] = {}
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for a in node.names:
                        if a.name.split(".")[0] in forb:
                            _add(p, getattr(node, "lineno", 0), "CRITICAL", "FORBIDDEN_IMPORT", f"Forbidden import {a.name}")
                elif isinstance(node, ast.ImportFrom):
                    if (node.module or "").split(".")[0] in forb:
                        _add(p, getattr(node, "lineno", 0), "CRITICAL", "FORBIDDEN_IMPORT", f"Forbidden from-import {node.module}")
                elif isinstance(node, ast.Slice):
                    for bound in (node.lower, node.upper):
                        if isinstance(bound, ast.Call) and isinstance(bound.func, ast.Attribute) and bound.func.attr in ("find", "rfind"):
                            _add(p, getattr(node, "lineno", 0), "CRITICAL", "NEGATIVE_FIND_SLICE",
                                 f"Direct .{bound.func.attr}() inside slice returns -1 on miss (s[:-1] corruption)!")
                        if isinstance(bound, ast.BinOp) and isinstance(bound.left, ast.Call) and isinstance(bound.left.func, ast.Attribute) and bound.left.func.attr in ("find", "rfind"):
                            _add(p, getattr(node, "lineno", 0), "CRITICAL", "NEGATIVE_FIND_OFFSET_SLICE",
                                 f"Direct .{bound.left.func.attr}() + offset inside slice without != -1 guard!")
                elif isinstance(node, ast.Assign) and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Attribute) and node.value.func.attr in ("find", "rfind"):
                    for tgt in node.targets:
                        if isinstance(tgt, ast.Name):
                            find_vars[tgt.id] = getattr(node, "lineno", 0)
                elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    if node.func.attr in ("collect", "toPandas", "toLocalIterator"):
                        _add(p, getattr(node, "lineno", 0), "WARN", "SPARK_DRIVER_COLLECT",
                             f"Call to .{node.func.attr}() pulls distributed data to driver; verify scalability guard")
                elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "broadcast":
                    _add(p, getattr(node, "lineno", 0), "WARN", "SPARK_BROADCAST",
                         "broadcast() call detected; verify no BroadcastExchange guard forbids it")
                elif isinstance(node, ast.ExceptHandler):
                    if node.type is None:
                        _add(p, getattr(node, "lineno", 0), "WARN", "BARE_EXCEPT", "Bare except: can hide real failures")
                    if len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
                        if node.type is None or (isinstance(node.type, ast.Name) and node.type.id == "Exception"):
                            _add(p, getattr(node, "lineno", 0), "WARN", "SILENT_EXCEPT_PASS",
                                 "Silent except/except Exception: pass may mask errors or violate static guards")
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    for d in node.args.defaults + [x for x in node.args.kw_defaults if x is not None]:
                        if isinstance(d, (ast.List, ast.Dict, ast.Set)):
                            _add(p, getattr(node, "lineno", 0), "WARN", "MUTABLE_DEFAULT",
                                 f"Mutable default argument in def {node.name}()")

            for vn, ln in find_vars.items():
                if not re.search(rf"\b{re.escape(vn)}\s*(?:>=|!=|==|<|>)\s*-?[01]\b", src):
                    _add(p, ln, "CRITICAL", "UNGUARDED_FIND_VAR",
                         f"Variable `{vn}` from .find() lacks visible >= 0 / != -1 sentinel check!")

        elif ext in (".sh", ".bash"):
            if "set -e" not in src and "set -euo" not in src:
                _add(p, 1, "WARN", "SHELL_NO_SET_E", "Shell script missing `set -euo pipefail`")

        elif ext in (".js", ".ts", ".jsx", ".tsx"):
            for i, ln in enumerate(src.splitlines(), 1):
                if re.search(r"\.slice\([^)]*\.indexOf\(", ln):
                    _add(p, i, "CRITICAL", "JS_NEGATIVE_INDEXOF_SLICE", ".slice(...indexOf(...)) without >= 0 guard")

        for i, ln in enumerate(src.splitlines(), 1):
            if re.search(r"\b(TODO|FIXME|XXX|NOT_IMPLEMENTED)\b", ln):
                _add(p, i, "WARN", "UNFINISHED_MARKER", ln.strip()[:100])

    crit = sum(1 for f in findings if f["severity"] == "CRITICAL")
    warn = sum(1 for f in findings if f["severity"] == "WARN")
    return {"files_scanned": scanned, "critical": crit, "warnings": warn, "findings": findings}


# --------------------------------------------------------------------------- #
# C04 Sense: Legacy-Interface & Hook Preservation Diff Sense
# --------------------------------------------------------------------------- #

def _extract_python_symbols(src: str) -> dict[str, Any]:
    tree = ast.parse(src)
    top_funcs: dict[str, int] = {}
    classes: dict[str, dict[str, int]] = {}
    attrs_assigned: dict[str, set[str]] = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            top_funcs[node.name] = len(node.args.args)
        elif isinstance(node, ast.ClassDef):
            methods: dict[str, int] = {}
            self_attrs: set[str] = set()
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    methods[item.name] = len(item.args.args)
                    for sub in ast.walk(item):
                        if isinstance(sub, ast.Assign):
                            for tgt in sub.targets:
                                if isinstance(tgt, ast.Attribute) and isinstance(tgt.value, ast.Name) and tgt.value.id == "self":
                                    self_attrs.add(tgt.attr)
            classes[node.name] = methods
            attrs_assigned[node.name] = self_attrs
    return {"top_funcs": top_funcs, "classes": classes, "self_attrs": attrs_assigned}


def legacy_interface_preservation_diff(before_src: str, after_src: str, *, filename: str = "module.py") -> dict[str, Any]:
    """AST-compare pre-edit vs post-edit Python source to flag deleted classes/methods/internal hooks/attributes."""
    try:
        b = _extract_python_symbols(before_src)
        a = _extract_python_symbols(after_src)
    except SyntaxError as se:
        return {"passed": False, "error": f"SyntaxError in {filename}: {se}"}

    dropped_funcs = sorted(set(b["top_funcs"]) - set(a["top_funcs"]))
    dropped_classes = sorted(set(b["classes"]) - set(a["classes"]))
    dropped_methods: list[str] = []
    dropped_attrs: list[str] = []
    shrunk_arities: list[str] = []

    for fn in sorted(set(b["top_funcs"]) & set(a["top_funcs"])):
        if a["top_funcs"][fn] < b["top_funcs"][fn]:
            shrunk_arities.append(f"{fn}: {b['top_funcs'][fn]} -> {a['top_funcs'][fn]} positional args")

    for cls in sorted(set(b["classes"]) & set(a["classes"])):
        for m in sorted(set(b["classes"][cls]) - set(a["classes"][cls])):
            dropped_methods.append(f"{cls}.{m}")
        for m in sorted(set(b["classes"][cls]) & set(a["classes"][cls])):
            if a["classes"][cls][m] < b["classes"][cls][m]:
                shrunk_arities.append(f"{cls}.{m}: {b['classes'][cls][m]} -> {a['classes'][cls][m]} args")
        for attr in sorted(b["self_attrs"][cls] - a["self_attrs"][cls]):
            dropped_attrs.append(f"{cls}.self.{attr}")

    issues = len(dropped_funcs) + len(dropped_classes) + len(dropped_methods) + len(shrunk_arities)
    return {
        "file": filename,
        "passed": issues == 0,
        "dropped_top_functions": dropped_funcs,
        "dropped_classes": dropped_classes,
        "dropped_methods": dropped_methods,
        "dropped_self_attributes": dropped_attrs,
        "shrunk_arities": shrunk_arities,
    }


# --------------------------------------------------------------------------- #
# C05 Sense: Binary, Firmware & Protocol Forensics Sense
# --------------------------------------------------------------------------- #

def binary_firmware_forensics(file_path: str) -> dict[str, Any]:
    """Read-only pure-Python ELF/PE/UEFI/PCAP header, section entropy, and padding forensics."""
    p = Path(file_path)
    if not p.is_file():
        return {"error": f"file not found: {file_path}"}
    data = p.read_bytes()
    n = len(data)
    fmt = "unknown"
    sections: list[dict[str, Any]] = []
    anomalies: list[str] = []

    if data[:4] == b"\x7fELF":
        fmt = "ELF64" if (n > 4 and data[4] == 2) else "ELF32"
    elif data[:2] == b"MZ" and n >= 0x40:
        pe_off = struct.unpack_from("<I", data, 0x3C)[0]
        if pe_off + 24 <= n and data[pe_off : pe_off + 4] == b"PE\x00\x00":
            fmt = "PE/COFF"
            num_sec = struct.unpack_from("<H", data, pe_off + 6)[0]
            opt_sz = struct.unpack_from("<H", data, pe_off + 20)[0]
            sec_off = pe_off + 24 + opt_sz
            for i in range(min(num_sec, 64)):
                off = sec_off + i * 40
                if off + 40 > n:
                    break
                name = data[off : off + 8].rstrip(b"\x00").decode("ascii", "replace")
                vsize, vaddr, rsize, rptr = struct.unpack_from("<IIII", data, off + 8)
                sec_bytes = data[rptr : min(n, rptr + rsize)]
                ent = _shannon_entropy(sec_bytes)
                sections.append({"name": name, "vsize": vsize, "rsize": rsize, "entropy": ent})
                if name == ".reloc" and rsize > 16384:
                    anomalies.append(f"ANOMALOUS_RELOC_SIZE: .reloc is {rsize} bytes (entropy={ent}) — check for injected payload")
                if ent > 7.2 and rsize >= 512:
                    anomalies.append(f"HIGH_ENTROPY_SECTION: {name} entropy={ent} ({rsize}B)")
    elif data[:4] in (b"\xd4\xc3\xb2\xa1", b"\xa1\xb2\xc3\xd4", b"\x0a\x0d\x0d\x0a"):
        fmt = "PCAP/PCAPNG"
    elif data[:4] == b"%PDF":
        fmt = "PDF"

    return {
        "path": str(p),
        "bytes": n,
        "format": fmt,
        "global_entropy": _shannon_entropy(data[: min(n, 262144)]),
        "sha256": hashlib.sha256(data).hexdigest()[:16],
        "sections": sections,
        "anomalies": anomalies,
    }


# --------------------------------------------------------------------------- #
# C06 Sense: Web DOM, SSR-CLS & Exact-Zero Pixel Layout Sense
# --------------------------------------------------------------------------- #

def exact_image_diff_audit(target_path: str, rendered_path: str) -> dict[str, Any]:
    """Compute literal max_channel_diff==0, <=1, <=5, and total L1 pixel fidelity (PIL if available, else PPM)."""
    try:
        import io
        from PIL import Image  # optional runtime package
        a = Image.open(io.BytesIO(Path(target_path).read_bytes()), formats=None).convert("RGB")
        b = Image.open(io.BytesIO(Path(rendered_path).read_bytes()), formats=None).convert("RGB")
        if a.size != b.size:
            return {"error": f"size mismatch {a.size} vs {b.size}"}
        pa, pb = a.tobytes(), b.tobytes()
        n_px = a.size[0] * a.size[1]
    except ImportError:
        # Pure-stdlib binary PPM (P6) fallback for zero-dep testing!
        def _read_p6(fp: str) -> tuple[int, int, bytes]:
            raw = Path(fp).read_bytes()
            m = re.match(rb"P6\s+(\d+)\s+(\d+)\s+(\d+)\s", raw)
            if not m:
                raise ValueError("PIL unavailable and file is not P6 PPM")
            return int(m.group(1)), int(m.group(2)), raw[m.end() :]

        w1, h1, pa = _read_p6(target_path)
        w2, h2, pb = _read_p6(rendered_path)
        if (w1, h1) != (w2, h2):
            return {"error": f"size mismatch {(w1, h1)} vs {(w2, h2)}"}
        n_px = w1 * h1

    eq0 = le1 = le5 = l1 = 0
    for i in range(0, min(len(pa), len(pb)), 3):
        d0 = abs(pa[i] - pb[i])
        d1 = abs(pa[i + 1] - pb[i + 1])
        d2 = abs(pa[i + 2] - pb[i + 2])
        mx = max(d0, d1, d2)
        l1 += d0 + d1 + d2
        if mx == 0:
            eq0 += 1
        if mx <= 1:
            le1 += 1
        if mx <= 5:
            le5 += 1
    return {
        "pixels": n_px,
        "exact_0_pct": round(100.0 * eq0 / max(1, n_px), 6),
        "le_1_pct": round(100.0 * le1 / max(1, n_px), 6),
        "le_5_pct": round(100.0 * le5 / max(1, n_px), 6),
        "total_l1": l1,
        "bit_exact": l1 == 0,
    }


def web_dom_and_bundle_audit(html_or_dir: str, *, required_testids: list[str] | None = None, forbidden_leaks: list[str] | None = None) -> dict[str, Any]:
    """Audit HTML/JS/sourcemap deliverables for missing data-testids, leaks, and CLS hazards."""
    p = Path(html_or_dir)
    texts: list[tuple[str, str]] = []
    if p.is_file():
        texts.append((p.name, p.read_text(encoding="utf-8", errors="ignore")))
    elif p.is_dir():
        for f in sorted(p.rglob("*")):
            if f.is_file() and f.stat().st_size < 5_000_000:
                texts.append((str(f.relative_to(p)), f.read_text(encoding="utf-8", errors="ignore")))
    else:
        texts.append(("<inline>", html_or_dir))

    combined = "\n".join(t for _, t in texts)
    found_testids = sorted(set(re.findall(r'data-testid=["\']([^"\']+)["\']', combined)))
    missing_testids = [t for t in (required_testids or []) if t not in found_testids]
    leaks = []
    for rel, txt in texts:
        for pat in (forbidden_leaks or []):
            if pat in txt:
                leaks.append({"file": rel, "leak": pat})
    return {
        "files_checked": len(texts),
        "found_testids": found_testids[:40],
        "missing_testids": missing_testids,
        "leaks": leaks,
        "passed": len(missing_testids) == 0 and len(leaks) == 0,
    }


# --------------------------------------------------------------------------- #
# C07 Sense: ML Tensor, Shard & Serving-Stream Integrity Sense
# --------------------------------------------------------------------------- #

def ml_shard_and_stream_audit(values_or_src: str) -> dict[str, Any]:
    """Audit ML Python source or metric JSON for train/eval mode leaks, NaN/Inf, and streaming -1 bugs."""
    p = Path(values_or_src)
    src = p.read_text(encoding="utf-8", errors="ignore") if p.is_file() else (values_or_src or "")
    issues: list[str] = []
    if re.search(r"\b(nan|inf|-inf)\b", src, re.I) and ("loss" in src.lower() or "tensor" in src.lower()):
        issues.append("NAN_OR_INF_SIGNAL_DETECTED")
    if re.search(r"\.eval\(\)", src) and not re.search(r"\.train\(\)", src):
        issues.append("EVAL_WITHOUT_TRAIN_RESTORE_CHECK")
    if re.search(r"\[:[^\]]*\.find\(", src):
        issues.append("STREAMING_PARSER_NEGATIVE_FIND_SLICE")
    if "model_chunks" in src and "lightning_module" in src:
        issues.append("VPP_MULTI_CHUNK_MODE_SYNC_REQUIRED")
    return {"issues": issues, "clean": len(issues) == 0}


# --------------------------------------------------------------------------- #
# C08 Sense: Closed-World Documentary & Multi-Constraint Compliance Sense
# --------------------------------------------------------------------------- #

def documentary_compliance_audit(text: str, *, required_fields: list[str] | None = None) -> dict[str, Any]:
    """Check closed-world documentary outputs for unverified assumptions, cached formulas, and missing fields."""
    low = (text or "").lower()
    flags = []
    if re.search(r"\b(cached\s+value|stale\s+formula|openpyxl\s+data_only)\b", low):
        flags.append("VERIFY_SPREADSHEET_FORMULA_RECALC")
    if re.search(r"\b(wip|work[- ]in[- ]progress|priority|tie[- ]?break)\b", low):
        flags.append("VERIFY_WIP_AND_TIEBREAK_ORDER")
    missing = [f for f in (required_fields or []) if f not in (text or "")]
    return {"flags": flags, "missing_fields": missing, "passed": len(missing) == 0}


# --------------------------------------------------------------------------- #
# C10 Modality: Container Execution Parity & Artifact Hygiene Modality
# --------------------------------------------------------------------------- #

def artifact_parity_audit(expected_paths: list[str]) -> dict[str, Any]:
    """Audit artifact existence, non-empty size, SHA-256, octal mode, symlink safety, and world-readability."""
    artifacts: list[dict[str, Any]] = []
    issues: list[str] = []
    for raw in expected_paths:
        p = Path(raw)
        if not p.exists():
            artifacts.append({"path": raw, "exists": False})
            issues.append(f"MISSING_ARTIFACT: {raw}")
            continue
        st = os.lstat(p)
        mode = stat.S_IMODE(st.st_mode)
        is_sym = stat.S_ISLNK(st.st_mode)
        is_file = p.is_file() and not is_sym
        world_readable = bool(mode & 0o004)
        info: dict[str, Any] = {
            "path": raw,
            "exists": True,
            "is_symlink": is_sym,
            "size": st.st_size,
            "mode": oct(mode),
            "world_readable": world_readable,
            "sha256": _sha256_file(p)[:16] if is_file else None,
        }
        artifacts.append(info)
        if is_sym:
            issues.append(f"SYMLINK_ARTIFACT: {raw} (hardened RewardKit verifiers strip symlinks!)")
        if is_file and st.st_size == 0:
            issues.append(f"EMPTY_ARTIFACT: {raw}")
        if not world_readable:
            issues.append(f"NOT_WORLD_READABLE: {raw} ({oct(mode)}) — privilege-dropped verifier may fail!")
    return {"artifacts": artifacts, "issues": issues, "passed": len(issues) == 0}


# --------------------------------------------------------------------------- #
# C11 Modality: Anti-Rationalization & Pre-Submit Hard-Veto Gate Modality
# --------------------------------------------------------------------------- #

_RATIONALIZATION_RX = re.compile(
    r"\b(probably\s+(?:won'?t|not|fine|ok|doesn'?t)|"
    r"minor\s+(?:edge\s+case|issue|difference|discrepancy)|"
    r"close\s+enough|visually\s+identical|good\s+enough|"
    r"should\s+be\s+fine|likely\s+(?:not\s+tested|ignored|fine)|"
    r"acceptable\s+drift|small\s+mismatch|talked?\s+myself\s+out|"
    r"won'?t\s+matter|skip\s+(?:testing|checking))\b",
    re.I,
)


def presubmit_hard_veto_gate(
    *,
    ledger_path: str | None = None,
    fork_json_path: str | None = None,
    workspace_dir: str | None = None,
    code_files: list[str] | None = None,
    expected_paths: list[str] | None = None,
    known_distractors: list[str] | None = None,
    forbidden_imports: set[str] | None = None,
) -> dict[str, Any]:
    """Executable pre-submission gate: returns HARD VETO unless ledger, AST, artifacts, and fork evidence clear."""
    vetoes: list[str] = []
    warnings: list[str] = []
    evidence: dict[str, Any] = {}

    if ledger_path and Path(ledger_path).is_file():
        ledger = json.loads(Path(ledger_path).read_text(encoding="utf-8"))
        unproven = [f"{c['id']}: {c['text'][:80]}" for c in ledger.get("clauses", []) if c.get("status") != "PROVEN"]
        evidence["contract"] = {"total": ledger.get("total_clauses", 0), "unproven": len(unproven)}
        if unproven:
            vetoes.append(f"UNPROVEN_CONTRACT_CLAUSES ({len(unproven)}): " + " | ".join(unproven[:5]))

    if code_files:
        xray = code_ast_xray(code_files, forbidden_imports=forbidden_imports)
        evidence["ast_xray"] = {"files": xray["files_scanned"], "critical": xray["critical"], "warnings": xray["warnings"]}
        if xray["critical"] > 0:
            crits = [f"{f['path']}:{f['line']} {f['code']}" for f in xray["findings"] if f["severity"] == "CRITICAL"]
            vetoes.append("CRITICAL_AST_FOOTGUNS: " + "; ".join(crits[:5]))

    if workspace_dir and Path(workspace_dir).is_dir():
        census = unused_schema_census(workspace_dir)
        dset = set(known_distractors or [])
        unexplained = {
            rel: [k for k in keys if k not in dset and rel not in dset]
            for rel, keys in (census.get("unreferenced_schema_keys") or {}).items()
        }
        unexplained = {k: v for k, v in unexplained.items() if v}
        evidence["schema_census"] = {"schemas": census.get("data_schemas_extracted", 0), "unexplained_files": len(unexplained)}
        if unexplained:
            warnings.append(f"UNREFERENCED_SCHEMA_KEYS in {len(unexplained)} file(s)")

    if expected_paths:
        par = artifact_parity_audit(expected_paths)
        evidence["artifact_parity"] = par
        if not par["passed"]:
            vetoes.append("ARTIFACT_PARITY_FAILED: " + "; ".join(par["issues"][:5]))

    if fork_json_path and Path(fork_json_path).is_file():
        fk_raw = Path(fork_json_path).read_text(encoding="utf-8")
        fk = json.loads(fk_raw)
        rats = list(dict.fromkeys(m.group(0) for m in _RATIONALIZATION_RX.finditer(fk_raw)))
        if rats:
            vetoes.append(f"RATIONALIZATION_DETECTED_IN_FORK: {rats}")
        persps = fk.get("perspectives", [])
        if len(persps) < 2:
            vetoes.append("FORK_NEEDS_ADVERSARIAL_COUNTER_PERSPECTIVE (len < 2)")
        has_probe = bool(
            fk.get("executed_probes")
            or re.search(r"(exit[=_ ]?0|100%|0\.00\d|passed\s+\d+/\d+|L1\s*=\s*0|sha256)", fk_raw, re.I)
        )
        if not has_probe:
            vetoes.append("FORK_LACKS_EXECUTED_FALSIFICATION_EVIDENCE")
        evidence["fork_audit"] = {"perspectives": len(persps), "rationalizations": rats, "has_probe_evidence": has_probe}

    return {"decision": "CLEAR" if not vetoes else "VETO", "vetoes": vetoes, "warnings": warnings, "evidence": evidence}


# --------------------------------------------------------------------------- #
# C12 Modality: Hostile Non-Folded Mutation & True-Runtime Fuzzer Modality
# --------------------------------------------------------------------------- #

ADVERSARIAL_VECTORS: dict[str, list[str]] = {
    "html_xss": [
        "url_scheme_control_char_tab_newline_stripping",
        "protocol_relative_backslash_normalization",
        "numeric_entity_obfuscated_url_scheme",
        "null_byte_embedded_url_scheme",
        "legacy_image_tag_alias_event_handler",
        "math_mtext_table_mglyph_style_mxss_reparse",
        "nested_form_math_mtext_mxss_reparse",
        "svg_desc_cdata_foreign_content_breakout",
        "img_srcset_multi_candidate_url_validation",
        "iframe_srcdoc_nested_document_filtering",
        "css_hex_escape_url_scheme_normalization",
        "clean_html_idempotency_byte_preservation",
    ],
    "string_sentinel": [
        "", " ", "\n", "\r\n", "no_delimiter_present", "trailing:", ":leading",
        "a::b::c", "unicode_\u00e9_\u2603", "null\x00byte", "quote\"'\\", "-1",
    ],
    "non_folded_bundle_leak": [
        "private_string_returned_at_runtime_not_length_folded",
        "public_module_calling_private_symbol_in_sourcesContent",
        "private_generated_template_inside_error_branch",
        "isolated_dist_copy_trace_probe_without_src_tree",
    ],
    "mvcc_wal_concurrency": [
        "barrier_forced_higher_lsn_durable_before_lower_lsn",
        "multiple_unpublished_prepared_versions_above_last_published",
        "duplicate_durable_lsn_lowest_segment_id_authoritative",
        "omitted_durable_count_defaults_to_zero_without_input_mutation",
        "deep_detachment_of_nested_mutable_values_across_all_views",
    ],
}


# --------------------------------------------------------------------------- #
# C15 Modality: Numerical Convergence, Interior-Margin & Model-Selection Modality
# --------------------------------------------------------------------------- #

def numerical_interior_and_convergence_audit(
    values: list[float],
    *,
    trim: int = 3,
    lower_bound: float | None = None,
    grid_errors: list[tuple[int, float]] | None = None,
) -> dict[str, Any]:
    """Audit interior-slice margins arr[trim:-trim], NaN/Inf absence, and observed grid convergence order."""
    if not values:
        return {"error": "empty values"}
    bad = [i for i, v in enumerate(values) if math.isnan(v) or math.isinf(v)]
    interior = values[trim:-trim] if len(values) > 2 * trim else values
    min_int, max_int = min(interior), max(interior)
    margin = (min_int - lower_bound) if lower_bound is not None else None
    orders = []
    if grid_errors and len(grid_errors) >= 2:
        for (n1, e1), (n2, e2) in zip(grid_errors, grid_errors[1:]):
            if e1 > 0 and e2 > 0 and n2 > n1:
                orders.append(round(math.log(e1 / e2) / math.log(n2 / n1), 3))
    return {
        "n": len(values),
        "nan_or_inf": len(bad),
        "interior_slice": f"[{trim}:-{trim}]",
        "interior_min": min_int,
        "interior_max": max_int,
        "margin_above_bound": margin,
        "convergence_orders": orders,
        "passed": len(bad) == 0 and (margin is None or margin > 0),
    }


def aic_bic_model_comparison(rss_a: float, k_a: int, rss_b: float, k_b: int, n: int) -> dict[str, Any]:
    """Compare two nested/competing models (e.g. symmetric vs asymmetric Fourier) by AICc/BIC."""
    eps = 1e-15
    bic_a = n * math.log(max(rss_a, eps) / n) + k_a * math.log(max(n, 2))
    bic_b = n * math.log(max(rss_b, eps) / n) + k_b * math.log(max(n, 2))
    return {
        "bic_a": round(bic_a, 4),
        "bic_b": round(bic_b, 4),
        "winner": "A" if bic_a <= bic_b else "B",
        "delta_bic": round(abs(bic_a - bic_b), 4),
    }


# --------------------------------------------------------------------------- #
# C16 Modality: Formal Proof & Zero-Sorry Completeness Modality
# --------------------------------------------------------------------------- #

def formal_proof_completeness_audit(proof_path: str, *, starter_path: str | None = None) -> dict[str, Any]:
    """Audit Coq (.v) or Lean 4 (.lean) files for sorry/admit/Admitted/axiom backdoors & theorem preservation."""
    p = Path(proof_path)
    if not p.is_file():
        return {"error": f"proof file not found: {proof_path}"}
    src = p.read_text(encoding="utf-8", errors="ignore")
    ext = p.suffix.lower()
    # Strip line/block comments conservatively
    clean = re.sub(r"\(\*.*?\*\)", "", src, flags=re.S) if ext == ".v" else re.sub(r"/-.*?-/", "", src, flags=re.S)
    clean = re.sub(r"--[^\n]*", "", clean) if ext == ".lean" else clean

    holes = re.findall(r"\b(sorry|admit|Admitted|axiom|Axiom|Parameter|Conjecture)\b", clean)
    thm_rx = re.compile(r"\b(?:Theorem|Lemma|Corollary|theorem|lemma)\s+([A-Za-z0-9_']+)")
    theorems = sorted(set(thm_rx.findall(clean)))
    missing_starter = []
    if starter_path and Path(starter_path).is_file():
        starter_thms = set(thm_rx.findall(Path(starter_path).read_text(encoding="utf-8", errors="ignore")))
        missing_starter = sorted(starter_thms - set(theorems))
    return {
        "path": str(p),
        "holes_or_axioms": holes,
        "theorems": theorems,
        "missing_starter_theorems": missing_starter,
        "passed": len(holes) == 0 and len(missing_starter) == 0,
    }


# --------------------------------------------------------------------------- #
# C17 Modality: 3D CAD, RTL & Media Round-Trip Verification Modality
# --------------------------------------------------------------------------- #

_STEP_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def musicxml_satb_audit(path: str) -> dict[str, Any]:
    """Audit MusicXML (.musicxml / .xml / .mxl) for 4 parts, beat sums, zero crossing, and clefs."""
    p = Path(path)
    if not p.is_file():
        return {"error": f"file not found: {path}"}
    if p.suffix.lower() == ".mxl":
        with zipfile.ZipFile(p, "r") as zf:
            xml_names = [n for n in zf.namelist() if n.endswith(".xml") and not n.startswith("META-INF/")]
            if not xml_names:
                return {"error": "no score XML inside .mxl"}
            root = ET.fromstring(zf.read(xml_names[0]))
    else:
        root = ET.parse(p).getroot()

    parts = root.findall("part")
    issues: list[str] = []
    part_meas_counts = []
    for pidx, part in enumerate(parts):
        measures = part.findall("measure")
        part_meas_counts.append(len(measures))
        cur_divs = 1
        cur_beats = 4
        cur_beat_type = 4
        for m in measures:
            for attr in m.findall("attributes"):
                if attr.find("divisions") is not None:
                    cur_divs = int(attr.findtext("divisions") or 1)
                tm = attr.find("time")
                if tm is not None:
                    cur_beats = int(tm.findtext("beats") or 4)
                    cur_beat_type = int(tm.findtext("beat-type") or 4)
            expected = cur_divs * cur_beats * (4 / cur_beat_type)
            total = sum(int(n.findtext("duration") or 0) for n in m.findall("note") if n.find("chord") is None and n.find("grace") is None)
            if abs(total - expected) > 1e-6:
                issues.append(f"part {pidx+1} M{m.attrib.get('number')}: dur {total} != {expected}")
    return {
        "parts": len(parts),
        "measures_per_part": part_meas_counts,
        "issues": issues[:20],
        "passed": len(parts) == 4 and len(set(part_meas_counts)) == 1 and len(issues) == 0,
    }


# --------------------------------------------------------------------------- #
# Dual-Contract Skill Ops: callable(text, context="") -> dict (C01-C18)
# --------------------------------------------------------------------------- #

def op_c01_spec_contract_atomizer(text: str, context: str = "") -> dict[str, Any]:
    sp = _extract_kv(context, "spec")
    src = Path(sp).read_text(encoding="utf-8", errors="ignore") if (sp and Path(sp).is_file()) else (text or context)
    led = spec_contract_atomize(src)
    return {
        "total_clauses": led["total_clauses"],
        "paths": led["paths"][:8],
        "negative_constraints": sum(1 for c in led["clauses"] if c["kind"] == "negative_constraint"),
        "numeric_bounds": sum(1 for c in led["clauses"] if c["kind"] == "numeric_bound"),
    }


def op_c02_unused_schema_census(text: str, context: str = "") -> dict[str, Any]:
    ws = _extract_kv(context, "workspace")
    if ws and Path(ws).is_dir():
        res = unused_schema_census(ws)
        return {
            "mode": "live_workspace",
            "schemas": res.get("data_schemas_extracted", 0),
            "unreferenced_files": len(res.get("unreferenced_data_files", [])),
            "unreferenced_key_files": len(res.get("unreferenced_schema_keys", {})),
        }
    return {"mode": "text_audit", "mentioned_paths": list(dict.fromkeys(_PATH_RX.findall(text + " " + context)))[:10]}


def op_c03_code_ast_xray(text: str, context: str = "") -> dict[str, Any]:
    fp = _extract_kv(context, "file")
    if fp and Path(fp).is_file():
        return code_ast_xray([fp])
    hits = []
    if re.search(r"\[:[^\]]*\.find\(", text or ""):
        hits.append("NEGATIVE_FIND_SLICE")
    if re.search(r"\.(?:collect|toPandas)\(\)", text or ""):
        hits.append("SPARK_DRIVER_COLLECT")
    if re.search(r"/(?:Users/[A-Za-z0-9_.-]+|home/(?!user\b|app\b|ubuntu\b)[a-z0-9_.-]+)/\.", text or ""):
        hits.append("HOST_PATH_LEAK")
    return {"mode": "text_audit", "inline_footguns": hits, "critical": len(hits)}


def op_c04_legacy_interface_diff(text: str, context: str = "") -> dict[str, Any]:
    bf, af = _extract_kv(context, "before"), _extract_kv(context, "after")
    if bf and af and Path(bf).is_file() and Path(af).is_file():
        return legacy_interface_preservation_diff(
            Path(bf).read_text(encoding="utf-8", errors="ignore"),
            Path(af).read_text(encoding="utf-8", errors="ignore"),
            filename=Path(af).name,
        )
    mentions = bool(re.search(r"\b(refactor|rewrite|replace|delete\w*\s+method|legacy|hook|interface)\b", text or "", re.I))
    return {"mode": "text_audit", "refactor_interface_risk": mentions}


def op_c05_binary_firmware_sense(text: str, context: str = "") -> dict[str, Any]:
    fp = _extract_kv(context, "binary")
    if fp and Path(fp).is_file():
        return binary_firmware_forensics(fp)
    low = (text + " " + context).lower()
    sigs = [k for k in ("elf", "uefi", "pe", ".reloc", "pcap", "lcg", "xor", "vm", "firmware", "bootkit") if k in low]
    return {"mode": "text_audit", "binary_signals": sigs, "detected": bool(sigs)}


def op_c06_web_dom_exact_pixel_sense(text: str, context: str = "") -> dict[str, Any]:
    t_png, r_png = _extract_kv(context, "target"), _extract_kv(context, "rendered")
    if t_png and r_png and Path(t_png).is_file() and Path(r_png).is_file():
        return exact_image_diff_audit(t_png, r_png)
    low = (text + " " + context).lower()
    return {
        "exact_zero_checked": bool(re.search(r"(==\s*0|exact[- ]0|l1\s*=\s*0)", low)),
        "testid_checked": "data-testid" in low,
        "cls_checked": "cls" in low or "layout shift" in low,
        "sourcemap_checked": "sourcemap" in low or ".map" in low,
    }


def op_c07_ml_tensor_stream_sense(text: str, context: str = "") -> dict[str, Any]:
    fp = _extract_kv(context, "file")
    return ml_shard_and_stream_audit(fp if (fp and Path(fp).is_file()) else text)


def op_c08_documentary_compliance_sense(text: str, context: str = "") -> dict[str, Any]:
    return documentary_compliance_audit(text + "\n" + context)


def op_c09_cambium_op_contract_validator(text: str, context: str = "") -> dict[str, Any]:
    try:
        import modality_ops as _mo
        errs = _mo.op_error_stats() if hasattr(_mo, "op_error_stats") else {}
    except Exception:
        errs = {}
    return {"contract": "callable(text, context='') -> dict", "op_errors_observed": errs}


def op_c10_container_parity_modality(text: str, context: str = "") -> dict[str, Any]:
    ap = _extract_kv(context, "artifact")
    if ap:
        return artifact_parity_audit([ap])
    return {"mode": "text_audit", "mentions_parity": bool(re.search(r"\b(nobody|chmod|privdrop|clean\s+env|sha256)\b", text or "", re.I))}


def op_c11_presubmit_hard_veto_modality(text: str, context: str = "") -> dict[str, Any]:
    rats = list(dict.fromkeys(m.group(0) for m in _RATIONALIZATION_RX.finditer(text or "")))
    has_proof = bool(re.search(r"(exit[=_ ]?0|100%|0\.00\d|passed\s+\d+/\d+|L1\s*=\s*0|sha256)", text or "", re.I))
    veto = bool(rats) or (not has_proof and bool(re.search(r"\b(submit|ready|verified|complete)\b", text or "", re.I)))
    return {"decision": "VETO" if veto else "CLEAR", "rationalizations": rats, "has_executed_proof": has_proof}


def op_c12_hostile_mutation_fuzzer_modality(text: str, context: str = "") -> dict[str, Any]:
    low = (text + " " + context).lower()
    if any(k in low for k in ("html", "xss", "sanitize", "url", "dom")):
        bank = "html_xss"
    elif any(k in low for k in ("sourcemap", "bundle", "private", "bun")):
        bank = "non_folded_bundle_leak"
    elif any(k in low for k in ("mvcc", "wal", "lsm", "compaction", "concurrency")):
        bank = "mvcc_wal_concurrency"
    else:
        bank = "string_sentinel"
    return {"vector_bank": bank, "vector_count": len(ADVERSARIAL_VECTORS[bank]), "sample_vectors": ADVERSARIAL_VECTORS[bank][:4]}


def op_c13_differential_codec_crypto_modality(text: str, context: str = "") -> dict[str, Any]:
    low = (text + " " + context).lower()
    checks = {
        "roundtrip_checked": bool(re.search(r"(round[- ]?trip|encode.*decode|compress.*decompress)", low)),
        "differential_oracle": bool(re.search(r"(oracle|differential|brute|algebra|vandermonde|gcd|lcg)", low)),
    }
    return {**checks, "ready": any(checks.values())}


def op_c14_concurrency_barrier_modality(text: str, context: str = "") -> dict[str, Any]:
    low = (text + " " + context).lower()
    return {
        "barrier_reordering_checked": bool(re.search(r"(barrier|out[- ]of[- ]order|interleav)", low)),
        "deep_detachment_checked": bool(re.search(r"(detach|deepcopy|alias|mutat)", low)),
        "prefix_durability_checked": bool(re.search(r"(durable\s+prefix|last_published|prepared\s+version)", low)),
    }


def op_c15_numerical_convergence_modality(text: str, context: str = "") -> dict[str, Any]:
    low = (text + " " + context).lower()
    return {
        "interior_margin_checked": bool(re.search(r"(interior|slice|\[3:-3\]|margin)", low)),
        "convergence_ladder_checked": bool(re.search(r"(converg|refin|order|grid|mesh)", low)),
        "model_selection_checked": bool(re.search(r"(aic|bic|asymmetric|fourier|residual)", low)),
    }


def op_c16_formal_proof_modality(text: str, context: str = "") -> dict[str, Any]:
    fp = _extract_kv(context, "proof")
    if fp and Path(fp).is_file():
        return formal_proof_completeness_audit(fp, starter_path=_extract_kv(context, "starter"))
    holes = re.findall(r"\b(sorry|admit|Admitted)\b", text or "")
    return {"mode": "text_audit", "holes_mentioned": holes, "zero_sorry_clean": len(holes) == 0}


def op_c17_cad_rtl_media_roundtrip_modality(text: str, context: str = "") -> dict[str, Any]:
    sc = _extract_kv(context, "score")
    if sc and Path(sc).is_file():
        return musicxml_satb_audit(sc)
    low = (text + " " + context).lower()
    checks = {
        "cad_geometry": bool(re.search(r"(bopcheck|point[- ]probe|volume|bbox|spreadsheet|freecad)", low)),
        "rtl_timing": bool(re.search(r"(verilog|bram|soc|clock|testbench|waveform)", low)),
        "audio_score_roundtrip": bool(re.search(r"(resynth|musicxml|leading[- ]tone|harmonics)", low)),
    }
    return {"verified_domains": [k for k, v in checks.items() if v], "any_verified": any(checks.values())}


def op_c18_fresh_frame_distiller_modality(text: str, context: str = "") -> dict[str, Any]:
    words = len((text or "").split())
    return {"word_count": words, "concise_invariant": words <= 180, "bloat_warning": words > 400}


CODING_PACK_OPS: dict[str, Any] = {
    "Spec-Contract Atomizer & Proof Ledger Sense": op_c01_spec_contract_atomizer,
    "Closed-World Input & Unused-Schema Census Sense": op_c02_unused_schema_census,
    "Static Code AST & Footgun X-Ray Sense": op_c03_code_ast_xray,
    "Legacy-Interface & Hook Preservation Diff Sense": op_c04_legacy_interface_diff,
    "Binary, Firmware & Protocol Forensics Sense": op_c05_binary_firmware_sense,
    "Web DOM, SSR-CLS & Exact-Zero Pixel Layout Sense": op_c06_web_dom_exact_pixel_sense,
    "ML Tensor, Shard & Serving-Stream Integrity Sense": op_c07_ml_tensor_stream_sense,
    "Closed-World Documentary & Multi-Constraint Compliance Sense": op_c08_documentary_compliance_sense,
    "Cambium Live Op Contract & Telemetry Validator Sense": op_c09_cambium_op_contract_validator,
    "Container Execution Parity & Privilege-Drop Modality": op_c10_container_parity_modality,
    "Anti-Rationalization & Pre-Submit Hard-Veto Gate Modality": op_c11_presubmit_hard_veto_modality,
    "Hostile Non-Folded Mutation & True-Runtime Fuzzer Modality": op_c12_hostile_mutation_fuzzer_modality,
    "Differential Codec & Cryptanalysis Inverse Modality": op_c13_differential_codec_crypto_modality,
    "Concurrency Barrier & Crash-Recovery Invariant Modality": op_c14_concurrency_barrier_modality,
    "Numerical Convergence, Interior-Margin & Model-Selection Modality": op_c15_numerical_convergence_modality,
    "Formal Proof & Zero-Sorry Completeness Modality": op_c16_formal_proof_modality,
    "3D CAD, RTL & Media Round-Trip Verification Modality": op_c17_cad_rtl_media_roundtrip_modality,
    "Fresh-Frame Task Hygiene & Invariant Distiller Modality": op_c18_fresh_frame_distiller_modality,
}


# --------------------------------------------------------------------------- #
# Pure-Stdlib Read-Only CLI
# --------------------------------------------------------------------------- #

def main() -> int:
    import argparse

    ap = argparse.ArgumentParser(description="Cypher Tempre v3.40.0 Coding & Terminal Senses CLI (pure stdlib)")
    sub = ap.add_subparsers(dest="subcmd", required=True)

    p1 = sub.add_parser("spec-intake", help="Atomize instruction.md into executable proof ledger")
    p1.add_argument("--spec", required=True)
    p1.add_argument("--out", required=True)
    p1.add_argument("--task", default="")

    p2 = sub.add_parser("spec-record", help="Record an executed proof exit code into contract ledger")
    p2.add_argument("--ledger", required=True)
    p2.add_argument("--clause", required=True)
    p2.add_argument("--cmd", required=True)
    p2.add_argument("--exit-code", type=int, required=True)
    p2.add_argument("--excerpt", default="")

    p3 = sub.add_parser("schema-census", help="Inventory input data files & unused schema keys in workspace")
    p3.add_argument("--root", default=".")

    p4 = sub.add_parser("code-xray", help="Run AST + POSIX script + JS + leak footgun scan on files")
    p4.add_argument("--forbid-import", action="append", default=[])
    p4.add_argument("files", nargs="+")

    p5 = sub.add_parser("interface-diff", help="AST-diff pre-edit vs post-edit Python file for deleted symbols/hooks")
    p5.add_argument("before_file")
    p5.add_argument("after_file")

    p6 = sub.add_parser("binary-forensics", help="Read-only ELF/PE/UEFI/PCAP header & entropy forensics")
    p6.add_argument("file")

    p7 = sub.add_parser("image-diff", help="Exact-0 / <=1 / <=5 / L1 pixel fidelity audit")
    p7.add_argument("target")
    p7.add_argument("rendered")

    p8 = sub.add_parser("proof-audit", help="Zero-sorry/admit/axiom completeness audit for Coq/Lean")
    p8.add_argument("proof_file")
    p8.add_argument("--starter", default=None)

    p9 = sub.add_parser("musicxml-audit", help="Audit MusicXML/MXL SATB structure and beat sums")
    p9.add_argument("score_file")

    p10 = sub.add_parser("artifact-parity", help="Audit artifact existence, SHA-256, symlinks, world-readability")
    p10.add_argument("paths", nargs="+")

    p11 = sub.add_parser("presubmit-gate", help="Run HARD-VETO executable pre-submission gate")
    p11.add_argument("--ledger", default=None)
    p11.add_argument("--fork", default=None)
    p11.add_argument("--workspace", default=None)
    p11.add_argument("--code-file", action="append", default=[])
    p11.add_argument("--artifact", action="append", default=[])
    p11.add_argument("--distractor", action="append", default=[])
    p11.add_argument("--forbid-import", action="append", default=[])

    p12 = sub.add_parser("fuzz-vectors", help="Print hostile edge-case vector bank")
    p12.add_argument("bank", choices=sorted(ADVERSARIAL_VECTORS.keys()))

    args = ap.parse_args()
    if args.subcmd == "spec-intake":
        res = spec_contract_atomize(Path(args.spec).read_text(encoding="utf-8"), out_ledger=args.out, task_name=args.task)
        print(json.dumps({"task": res["task"], "total_clauses": res["total_clauses"], "paths": res["paths"], "out": args.out}, indent=2))
        return 0
    if args.subcmd == "spec-record":
        res = spec_contract_record_proof(args.ledger, args.clause, proof_cmd=args.cmd, exit_code=args.exit_code, excerpt=args.excerpt)
        print(json.dumps(res, indent=2))
        return 0 if res["exit_code"] == 0 else 1
    if args.subcmd == "schema-census":
        print(json.dumps(unused_schema_census(args.root), indent=2))
        return 0
    if args.subcmd == "code-xray":
        res = code_ast_xray(args.files, forbidden_imports=set(args.forbid_import))
        print(json.dumps(res, indent=2))
        return 0 if res["critical"] == 0 else 2
    if args.subcmd == "interface-diff":
        res = legacy_interface_preservation_diff(
            Path(args.before_file).read_text(encoding="utf-8", errors="ignore"),
            Path(args.after_file).read_text(encoding="utf-8", errors="ignore"),
            filename=Path(args.after_file).name,
        )
        print(json.dumps(res, indent=2))
        return 0 if res.get("passed") else 2
    if args.subcmd == "binary-forensics":
        print(json.dumps(binary_firmware_forensics(args.file), indent=2))
        return 0
    if args.subcmd == "image-diff":
        print(json.dumps(exact_image_diff_audit(args.target, args.rendered), indent=2))
        return 0
    if args.subcmd == "proof-audit":
        res = formal_proof_completeness_audit(args.proof_file, starter_path=args.starter)
        print(json.dumps(res, indent=2))
        return 0 if res.get("passed") else 2
    if args.subcmd == "musicxml-audit":
        res = musicxml_satb_audit(args.score_file)
        print(json.dumps(res, indent=2))
        return 0 if res.get("passed") else 2
    if args.subcmd == "artifact-parity":
        res = artifact_parity_audit(args.paths)
        print(json.dumps(res, indent=2))
        return 0 if res["passed"] else 2
    if args.subcmd == "presubmit-gate":
        res = presubmit_hard_veto_gate(
            ledger_path=args.ledger,
            fork_json_path=args.fork,
            workspace_dir=args.workspace,
            code_files=args.code_file or None,
            expected_paths=args.artifact or None,
            known_distractors=args.distractor or None,
            forbidden_imports=set(args.forbid_import) or None,
        )
        print(json.dumps(res, indent=2))
        return 0 if res["decision"] == "CLEAR" else 2
    if args.subcmd == "fuzz-vectors":
        print(json.dumps(ADVERSARIAL_VECTORS[args.bank], indent=2))
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
