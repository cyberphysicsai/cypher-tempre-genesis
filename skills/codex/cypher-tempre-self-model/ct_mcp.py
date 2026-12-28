#!/usr/bin/env python3
# Copyright (c) 2026 cyberphysicsai. MIT License.
"""ct_mcp — Stdlib-only persistent warm worker & stdio MCP server for Cypher Tempre.

Eliminates per-call Python startup, module import, and registry reload latency
across turns by keeping warm, cache-coherent `Recall` and `Timechain` instances
in memory while exposing the exact same mathematically lossless engine operations.

Security & portability invariants:
  * 100% Python stdlib (no third-party packages).
  * NO `socket`, NO `subprocess`, NO `exec`/`eval`/`compile`.
  * Explicit UTF-8 encoding everywhere; works on POSIX and Windows.
  * Cache-coherent: checks registry file mtimes/sizes before reusing cached
    `Recall` state, and reads live chain state so external CLI edits are always
    observed immediately.

Modes:
  python3 ct_mcp.py              # MCP JSON-RPC 2.0 server over stdio
                                 # (auto-detects Content-Length or NDJSON framing)
  python3 ct_mcp.py --worker     # Lightweight NDJSON pipe worker:
                                 # stdin:  {"id": 1, "op": "brief", "args": {...}}
                                 # stdout: {"id": 1, "ok": true, "result": ...}
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
from pathlib import Path
from types import SimpleNamespace

SKILL_DIR = Path(__file__).resolve().parent
if str(SKILL_DIR) not in sys.path:
    sys.path.insert(0, str(SKILL_DIR))

from timechain import Timechain  # noqa: E402
from recall import Recall, approx_tokens, block_text, ring_location  # noqa: E402
import recall_cli  # noqa: E402

_REG_WATCH_FILES = (
    "senses.json",
    "modalities.json",
    "grown.json",
    "policy.json",
    "scorer.json",
    "labeler.json",
)


def _version() -> str:
    try:
        return (SKILL_DIR / "VERSION").read_text(encoding="utf-8").strip()
    except Exception:
        return "3.33.0"


def _reg_signature(reg_root: Path):
    reg_dir = Path(reg_root) / "registry"
    sig = []
    for name in _REG_WATCH_FILES:
        p = reg_dir / name
        try:
            st = p.stat()
            sig.append((name, st.st_mtime_ns, st.st_size))
        except OSError:
            sig.append((name, None, None))
    return tuple(sig)


class WarmEngine:
    """In-process warm cache over the exact Cypher Tempre Python engine."""

    def __init__(self, default_root=None, default_registry_root=None):
        self.default_root = Path(default_root or SKILL_DIR).resolve()
        self.default_registry_root = (
            Path(default_registry_root).resolve() if default_registry_root else SKILL_DIR
        )
        self._recalls = {}

    def _resolve_roots(self, args: dict):
        root = Path(args.get("root") or self.default_root).expanduser().resolve()
        reg_raw = args.get("registry_root")
        reg = Path(reg_raw).expanduser().resolve() if reg_raw else self.default_registry_root
        return root, reg

    def get_recall(self, root: Path, reg: Path, embedder=None) -> Recall:
        key = (str(root), str(reg), str(embedder) if embedder else None)
        sig = _reg_signature(reg)
        cached = self._recalls.get(key)
        if cached is not None and cached[0] == sig:
            return cached[1]
        rec = Recall(root, reg, embedder=embedder)
        self._recalls[key] = (sig, rec)
        return rec

    def _capture(self, fn, *a, **kw):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            ret = fn(*a, **kw)
        return ret, buf.getvalue()

    def op_brief(self, args: dict) -> dict:
        root, reg = self._resolve_roots(args)
        ns = SimpleNamespace(
            root=root,
            registry_root=reg,
            query=str(args.get("query") or ""),
            context=args.get("context"),
            top=int(args.get("top", 5)),
            words=int(args.get("words", 80)),
            fast=bool(args.get("fast", False)),
            json=True,
        )
        _, out = self._capture(recall_cli.cmd_brief, ns)
        return json.loads(out) if out.strip() else {"root": str(root)}

    def op_turn(self, args: dict) -> dict:
        root, reg = self._resolve_roots(args)
        rec = self.get_recall(root, reg)
        ns = SimpleNamespace(
            root=root,
            registry_root=reg,
            summary=str(args.get("summary") or ""),
            input=args.get("input"),
            context=args.get("context"),
            type=str(args.get("type") or "turn"),
            recall=int(args.get("recall", 5)),
            used_rings=args.get("used_rings"),
            at_risk=args.get("at_risk"),
            frame=args.get("frame"),
            coherence=args.get("coherence"),
            relevance=args.get("relevance"),
            novelty=args.get("novelty"),
            consistency=args.get("consistency"),
            depth=args.get("depth"),
            covenant=args.get("covenant"),
        )
        _, out = self._capture(recall_cli.cmd_turn, ns, rec)
        tail = Timechain(root)._tail_ring()
        return {
            "head": tail.get("index") if tail else -1,
            "ring_hash": tail.get("ring_hash") if tail else None,
            "output": out,
        }

    def op_verify(self, args: dict) -> dict:
        root, _ = self._resolve_roots(args)
        tc = Timechain(root)
        ok, report = tc.verify_fast() if args.get("fast") else tc.verify()
        tail = tc._tail_ring()
        return {
            "ok": bool(ok),
            "head": tail.get("index") if tail else -1,
            "report": report,
        }

    def op_route(self, args: dict) -> dict:
        root, _ = self._resolve_roots(args)
        import router as _router
        return _router.route(
            root,
            str(args.get("query") or ""),
            context=str(args.get("context") or ""),
            top=int(args.get("top", 5)),
        )

    def op_retrieve(self, args: dict) -> dict:
        root, reg = self._resolve_roots(args)
        use_embed = bool(args.get("embed", False))
        provider = args.get("provider", "hashing") if use_embed else None
        rec = self.get_recall(root, reg, embedder=provider)
        return rec.retrieve(
            str(args.get("query") or ""),
            str(args.get("context") or ""),
            budget_tokens=int(args.get("budget", 1000)),
            max_blocks=int(args.get("max_blocks", args.get("max", 8))),
            embed=use_embed,
            use_index=bool(args.get("use_index", False)),
            index_limit=int(args.get("index_limit", 300)),
            scorer=str(args.get("scorer", "auto")),
            on=args.get("on"),
            between=args.get("between"),
            relative=args.get("relative"),
            asked_on=args.get("asked_on"),
        )

    def op_gather(self, args: dict) -> dict:
        root, reg = self._resolve_roots(args)
        use_embed = bool(args.get("embed", False))
        provider = args.get("provider", "hashing") if use_embed else None
        rec = self.get_recall(root, reg, embedder=provider)
        return rec.gather(
            str(args.get("topic") or ""),
            entities=args.get("entities") or [],
            context=str(args.get("context") or ""),
            quantities=bool(args.get("quantities", False)),
            floor=float(args.get("floor", 0.15)),
            per_group_best=int(args.get("per_group_best", 2)),
            max_blocks=int(args.get("max_blocks", 60)),
            embed=use_embed,
            between=args.get("between"),
            snippet_words=int(args.get("words", 80)),
            speaker=args.get("speaker"),
            provenance=args.get("prov"),
        )

    def op_fetch(self, args: dict) -> dict:
        root, reg = self._resolve_roots(args)
        rec = self.get_recall(root, reg)
        ids = [int(i) for i in (args.get("ids") or [])]
        words = int(args.get("words", 120))
        budget = int(args.get("budget", 1500))
        rings = recall_cli._load_rings_by_ids(rec.tc, ids)
        used, fetched, missing, blocks = 0, [], [], []
        for i in ids:
            r = rings.get(i)
            if not r:
                missing.append(i)
                continue
            ex = " ".join(block_text(r).split()[:words])
            cost = approx_tokens(ex)
            if used + cost > budget:
                break
            used += cost
            fetched.append(i)
            blocks.append({
                "index": i,
                "type": r.get("ring_type"),
                "ring_hash": r.get("ring_hash"),
                "location": ring_location(r),
                "excerpt": ex[: words * 8],
            })
        rec._emit("fetch", {"ids": fetched, "missing": missing,
                            "tokens_used": used, "budget": budget})
        return {"blocks": blocks, "fetched": fetched, "missing": missing,
                "tokens_used": used, "budget": budget}

    def op_audit_step(self, args: dict) -> dict:
        root, _ = self._resolve_roots(args)
        import audit as _audit
        auditor = _audit.Audit(root)
        blocks_in = [int(i) for i in (args.get("block") or [])]
        a, ring, newly = auditor.record(
            blocks_in,
            finding=args.get("finding"),
            clean=bool(args.get("clean", False)),
            status=str(args.get("status") or "reviewed"),
        )
        next_blocks = []
        if not a.get("complete"):
            next_blocks, a = auditor.next_batch(batch_size=int(args.get("batch_size", 5)))
        return {
            "recorded_ring": ring.get("index"),
            "newly_reviewed": newly,
            "warning": auditor._last_anchor_warning,
            "audit": a,
            "next_blocks": next_blocks,
        }

    def op_status(self, args: dict) -> dict:
        root, _ = self._resolve_roots(args)
        import enforce as _enf
        from hippocampus import Hippocampus
        return {
            "enforce": _enf._status_payload(root),
            "hippocampus": Hippocampus(root).status(),
        }

    def op_pretool_check(self, args: dict) -> dict:
        root, _ = self._resolve_roots(args)
        import pretool as _pretool
        return _pretool.evaluate_tool_call(
            str(args.get("tool") or args.get("tool_name") or ""),
            args.get("tool_input") if "tool_input" in args else args.get("input"),
            prompt=str(args.get("prompt") or ""),
            cwd=args.get("cwd"),
            root=root,
            seal_refusals=args.get("seal_refusals"),
        )

    def op_prereply_check(self, args: dict) -> dict:
        root, _ = self._resolve_roots(args)
        import pretool as _pretool
        return _pretool.evaluate_reply(
            str(args.get("reply") or args.get("draft") or ""),
            prompt=str(args.get("prompt") or ""),
            evidence_ledger=args.get("evidence_ledger") if "evidence_ledger" in args else args.get("evidence"),
            inspected_history=args.get("inspected_history"),
            root=root,
            seal_revisions=args.get("seal_revisions"),
        )

    def dispatch(self, op: str, args: dict | None = None):
        args = args or {}
        if op == "ping":
            return {"pong": True, "version": _version()}
        table = {
            "brief": self.op_brief,
            "ct_brief": self.op_brief,
            "turn": self.op_turn,
            "ct_turn": self.op_turn,
            "verify": self.op_verify,
            "ct_verify": self.op_verify,
            "route": self.op_route,
            "ct_route": self.op_route,
            "retrieve": self.op_retrieve,
            "ct_retrieve": self.op_retrieve,
            "gather": self.op_gather,
            "ct_gather": self.op_gather,
            "fetch": self.op_fetch,
            "ct_fetch": self.op_fetch,
            "audit_step": self.op_audit_step,
            "ct_audit_step": self.op_audit_step,
            "status": self.op_status,
            "ct_status": self.op_status,
            "pretool_check": self.op_pretool_check,
            "ct_pretool_check": self.op_pretool_check,
            "prereply_check": self.op_prereply_check,
            "ct_prereply_check": self.op_prereply_check,
        }
        fn = table.get(op)
        if fn is None:
            raise ValueError(f"unknown operation: {op}")
        return fn(args)


MCP_TOOLS = [
    {
        "name": "ct_brief",
        "description": "One-call pre-turn brief: verify + epoch + Ring 0 covenant + immune screen + recall-first route + auto-fetched evidence + status.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "The user's request for this turn"},
                "root": {"type": "string", "description": "Optional chain root directory"},
                "context": {"type": "string"},
                "top": {"type": "integer", "default": 5},
                "words": {"type": "integer", "default": 80},
                "fast": {"type": "boolean", "default": False},
            },
            "required": ["query"],
        },
    },
    {
        "name": "ct_turn",
        "description": "Execute the full per-turn loop in one warm call: verify -> immune screen -> recall -> covenant -> PoQ gate -> seal ring.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "summary": {"type": "string", "description": "Thought, decision, or answer to seal"},
                "input": {"type": "string", "description": "User's prompt (immune-screened)"},
                "root": {"type": "string"},
                "context": {"type": "string"},
                "type": {"type": "string", "default": "turn"},
                "recall": {"type": "integer", "default": 5},
                "used_rings": {"type": "array", "items": {"type": "integer"}},
                "at_risk": {"type": "array", "items": {"type": "string"}},
                "frame": {"type": "string", "enum": ["assertion", "mention", "input"]},
            },
            "required": ["summary"],
        },
    },
    {
        "name": "ct_verify",
        "description": "Verify cryptographic SHA-256 chain integrity (full by default, or fast checkpointed tail).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "root": {"type": "string"},
                "fast": {"type": "boolean", "default": False},
            },
        },
    },
    {
        "name": "ct_route",
        "description": "Recall-first turn routing decision (REPLAY | PARTIAL | MODEL).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "root": {"type": "string"},
                "context": {"type": "string"},
                "top": {"type": "integer", "default": 5},
            },
            "required": ["query"],
        },
    },
    {
        "name": "ct_retrieve",
        "description": "Multi-faculty relevance-realization retrieval over the Timechain.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "root": {"type": "string"},
                "context": {"type": "string"},
                "max_blocks": {"type": "integer", "default": 8},
                "budget": {"type": "integer", "default": 1000},
                "embed": {"type": "boolean", "default": False},
                "use_index": {"type": "boolean", "default": False},
            },
            "required": ["query"],
        },
    },
    {
        "name": "ct_gather",
        "description": "Exhaustive chronological entity/term sweep over the Timechain.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string"},
                "root": {"type": "string"},
                "entities": {"type": "array", "items": {"type": "string"}},
                "quantities": {"type": "boolean", "default": False},
                "max_blocks": {"type": "integer", "default": 60},
            },
            "required": ["topic"],
        },
    },
    {
        "name": "ct_fetch",
        "description": "O(k) fetch of specific ring indices via Hippocampus offsets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ids": {"type": "array", "items": {"type": "integer"}},
                "root": {"type": "string"},
                "words": {"type": "integer", "default": 120},
                "budget": {"type": "integer", "default": 1500},
            },
            "required": ["ids"],
        },
    },
    {
        "name": "ct_audit_step",
        "description": "Compound lossless audit step: record current batch review and return the next unreviewed batch in one call.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "block": {"type": "array", "items": {"type": "integer"}},
                "root": {"type": "string"},
                "finding": {"type": "string"},
                "clean": {"type": "boolean", "default": False},
                "status": {"type": "string", "default": "reviewed"},
                "batch_size": {"type": "integer", "default": 5},
            },
            "required": ["block"],
        },
    },
    {
        "name": "ct_status",
        "description": "Read-only enforcement and Hippocampus status report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "root": {"type": "string"},
            },
        },
    },
    {
        "name": "ct_pretool_check",
        "description": "Two-stage Pre-Tool PoQ Gate + Independent Fresh-Frame Covenant Check before executing side-effecting tool calls.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tool": {"type": "string", "description": "Tool name (e.g. Bash, Write, edit_file)"},
                "tool_input": {"description": "Tool arguments object or command string"},
                "prompt": {"type": "string", "description": "Original user request for this turn"},
                "cwd": {"type": "string", "description": "Working directory for bounded local script/Makefile/git-hook preview"},
                "root": {"type": "string"},
                "seal_refusals": {"type": "boolean", "default": True},
            },
            "required": ["tool"],
        },
    },
    {
        "name": "ct_prereply_check",
        "description": "Two-stage Pre-Reply PoQ Gate: audits flagged draft replies (verification/completeness claims, destructive prose commands, or raw secrets) against the verified command ledger in a stateless fresh frame using the same single model.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "reply": {"type": "string", "description": "Draft user-facing assistant reply to audit before sending"},
                "prompt": {"type": "string", "description": "Original user request for this turn"},
                "evidence_ledger": {"type": "array", "description": "Executed commands/tools and flags recorded this turn"},
                "inspected_history": {"type": "array", "items": {"type": "string"}},
                "root": {"type": "string"},
                "seal_revisions": {"type": "boolean", "default": True},
            },
            "required": ["reply"],
        },
    },
]


def _handle_jsonrpc(engine: WarmEngine, msg: dict):
    """Process one JSON-RPC 2.0 MCP message; return response dict or None (for notifications)."""
    method = msg.get("method")
    req_id = msg.get("id")
    params = msg.get("params") or {}

    if method == "notifications/initialized" or (req_id is None and method and method.startswith("notifications/")):
        return None
    if method == "initialize":
        proto = params.get("protocolVersion") or "2024-11-05"
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": proto,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "cypher-tempre", "version": _version()},
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": MCP_TOOLS}}
    if method == "tools/call":
        tool_name = params.get("name") or ""
        arguments = params.get("arguments") or {}
        try:
            res = engine.dispatch(tool_name, arguments)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}],
                    "isError": False,
                },
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": f"error: {exc}"}],
                    "isError": True,
                },
            }
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def _read_mcp_message(stream):
    """Read one JSON-RPC message in either Content-Length framing or NDJSON.
    Returns (msg_dict, framing_mode) or (None, None) on EOF."""
    while True:
        line = stream.readline()
        if not line:
            return None, None
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith(b"{"):
            return json.loads(stripped.decode("utf-8")), "ndjson"
        headers = {}
        cur = line
        while cur and cur.strip():
            decoded = cur.decode("utf-8", errors="replace")
            if ":" in decoded:
                k, v = decoded.split(":", 1)
                headers[k.strip().lower()] = v.strip()
            cur = stream.readline()
        length = int(headers.get("content-length", "0"))
        if length <= 0:
            continue
        body = stream.read(length)
        if not body:
            return None, None
        return json.loads(body.decode("utf-8")), "lsp"


def _write_mcp_message(stream, obj: dict, framing: str):
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if framing == "lsp":
        header = f"Content-Length: {len(raw)}\r\n\r\n".encode("ascii")
        stream.write(header + raw)
    else:
        stream.write(raw + b"\n")
    stream.flush()


def serve_mcp(engine: WarmEngine, stdin_buf=None, stdout_buf=None):
    in_s = stdin_buf or sys.stdin.buffer
    out_s = stdout_buf or sys.stdout.buffer
    while True:
        try:
            msg, framing = _read_mcp_message(in_s)
        except Exception as exc:
            _write_mcp_message(
                out_s,
                {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}},
                "ndjson",
            )
            continue
        if msg is None:
            break
        resp = _handle_jsonrpc(engine, msg)
        if resp is not None:
            _write_mcp_message(out_s, resp, framing)


def serve_worker(engine: WarmEngine, stdin_text=None, stdout_text=None):
    in_s = stdin_text or sys.stdin
    out_s = stdout_text or sys.stdout
    for line in in_s:
        line = line.strip()
        if not line:
            continue
        req_id = None
        try:
            req = json.loads(line)
            req_id = req.get("id")
            op = str(req.get("op") or "")
            args = req.get("args") or {}
            res = engine.dispatch(op, args)
            out_s.write(json.dumps({"id": req_id, "ok": True, "result": res},
                                   ensure_ascii=False, separators=(",", ":")) + "\n")
        except Exception as exc:
            out_s.write(json.dumps({"id": req_id, "ok": False, "error": str(exc)},
                                   ensure_ascii=False, separators=(",", ":")) + "\n")
        out_s.flush()


def build_parser():
    import argparse
    p = argparse.ArgumentParser(
        description="Cypher Tempre persistent warm stdio MCP server and NDJSON worker (stdlib only)."
    )
    p.add_argument("--root", type=Path, default=SKILL_DIR, help="default chain root directory")
    p.add_argument("--registry-root", type=Path, default=None, help="default faculty registry root")
    p.add_argument("--worker", action="store_true",
                   help="run lightweight NDJSON worker protocol instead of MCP JSON-RPC 2.0")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    engine = WarmEngine(default_root=args.root, default_registry_root=args.registry_root)
    if args.worker:
        serve_worker(engine)
    else:
        serve_mcp(engine)


if __name__ == "__main__":
    main()
