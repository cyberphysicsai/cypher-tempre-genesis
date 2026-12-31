#!/usr/bin/env python3
"""Regressions verifying that every fast-path optimization is mathematically
lossless, cryptographically sound, and synced across all five runtime bundles."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
BUNDLES = [REPO / "skills" / name / "cypher-tempre-self-model"
           for name in ("claude", "codex", "hermes", "nanoclaw", "openclaw")]
SKILL = BUNDLES[0]
sys.path.insert(0, str(SKILL))

import almanac  # noqa: E402
import embed  # noqa: E402
import guard  # noqa: E402
import hippocampus  # noqa: E402
import poq  # noqa: E402
import registry_store  # noqa: E402
import timechain  # noqa: E402

RESULTS = []


def check(name: str, ok: bool, detail: str = ""):
    RESULTS.append((name, bool(ok), detail))
    print(f"  {'ok  ' if ok else 'FAIL'} {name}" + (f"  {detail}" if detail and not ok else ""))


def test_embed_equivalence():
    e = embed.HashingEmbedder(256)
    a = e.embed("hash chain verification checkpoint integrity")
    b = e.embed("hash chain verification recall latency")
    ref_cos = max(0.0, sum(x * y for x, y in zip(a, b)))
    got_cos = embed.cosine(a, b)
    check("embed: cosine matches reference dot within 1e-12", abs(got_cos - ref_cos) < 1e-12,
          f"{got_cos} vs {ref_cos}")
    check("embed: deterministic vector output", a == e.embed("hash chain verification checkpoint integrity"))


def test_registry_cache_invalidation_same_size():
    tmp = Path(tempfile.mkdtemp(prefix="ct-regcache-"))
    try:
        reg_dir = tmp / "registry"
        reg_dir.mkdir(parents=True)
        p = reg_dir / "grown.json"
        valid = '{"registry":"grown","modalities":[],"senses":[]}'
        p.write_text(valid, encoding="utf-8")
        first = registry_store.load_registry(tmp, "grown.json", readonly=True)
        check("registry_store: valid read cached", first["registry"] == "grown")

        corrupt = '{"registry":"grown","modalities":[{,"senses":[]}'
        assert len(corrupt.encode("utf-8")) == len(valid.encode("utf-8"))
        p.write_text(corrupt, encoding="utf-8")
        caught = False
        try:
            registry_store.load_registry(tmp, "grown.json", readonly=True)
        except timechain.RegistryIntegrityError:
            caught = True
        check("registry_store: byte-exact cache fails closed on same-size in-place corruption", caught)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_almanac_and_guard_exact_equivalence():
    stamp = "2026-05-30 (Sat) 12:00"
    samples = [
        "ordinary engineering note with zero relative dates",
        "met Alice yesterday and hiked two weeks ago on last Tuesday",
        "booked flights before today and since last week",
        "earlier today I checked the day before yesterday report",
    ]
    for s in samples:
        hits = almanac.find_in_text(s, stamp)
        # Verify prefilter never misses any _PATTERNS match
        any_rx = any(rx.search(s) for rx, _ in almanac._PATTERNS)
        check(f"almanac prefilter exact on: {s[:30]}",
              bool(almanac._ANY_PATTERN.search(s)) == any_rx)
    check("almanac: resolves yesterday & two weeks ago",
          len(almanac.find_in_text(samples[1], stamp)) == 3)

    rings = [
        {"index": 1, "payload": {"summary": "Verified SHA-256 chain integrity and token locks."}},
        {"index": 2, "payload": {"summary": "Measured hippocampus inverted index lookup speed."}},
    ]
    cand = "Verified SHA-256 chain integrity; ungrounded claim about quantum bananas."
    rts = [set(poq.tokens(poq.ring_text(r))) for r in rings]
    rep_plain = guard.guard_report(cand, rings, context="integrity")
    rep_cached = guard.guard_report(cand, rings, context="integrity", _ring_token_sets=rts)
    check("guard: pre-tokenized _ring_token_sets produces identical report", rep_plain == rep_cached)


def test_prefix_receipt_tamper_detection():
    tmp = Path(tempfile.mkdtemp(prefix="ct-receipt-"))
    try:
        tc = timechain.Timechain(tmp)
        tc.genesis(name="ReceiptTest")
        tc.seal("turn", {"summary": "Ring one authentic content."})
        tc.seal("turn", {"summary": "Ring two authentic content."})
        ok, _, rings, receipt = tc._verify_and_capture()
        check("verify_and_capture: ok + captures 3 rings + receipt",
              ok and len(rings) == 3 and receipt is not None)

        # Append one valid ring -> receipt verification passes
        tc.seal("turn", {"summary": "Ring three appended after receipt."})
        ok2, _ = tc._verify_from_receipt(receipt)
        check("verify_from_receipt: passes on valid appended ring", ok2)

        # Flip 1 byte inside the already-verified prefix -> MUST detect tampering
        raw = tc.rings_path.read_bytes()
        tampered = raw.replace(b"Ring one authentic", b"Ring one TAMPERED!", 1)
        assert tampered != raw
        tc.rings_path.write_bytes(tampered)
        ok3, _ = tc._verify_from_receipt(receipt)
        check("verify_from_receipt: catches 1-byte tamper in verified prefix", not ok3)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_first_ring_and_brief():
    tmp = Path(tempfile.mkdtemp(prefix="ct-brief-"))
    try:
        tc = timechain.Timechain(tmp)
        tc.genesis(name="BriefTest")
        for i in range(6):
            tc.seal("turn", {"summary": f"Turn {i}: verified checkpoint integrity and hippocampus offset fetch."})
        hippocampus.Hippocampus(tmp).build()

        r0 = tc.first_ring()
        check("timechain.first_ring: returns genesis ring 0", r0 is not None and r0["index"] == 0)

        proc = subprocess.run(
            [sys.executable, str(SKILL / "recall.py"), "brief",
             "checkpoint integrity hippocampus offset fetch", "--root", str(tmp), "--json"],
            input="", text=True, capture_output=True, check=True,
        )
        payload = json.loads(proc.stdout)
        check("recall.py brief --json: verify ok", payload["verify"]["ok"] is True)
        check("recall.py brief --json: Ring 0 covenant present", payload["covenant"] == ["love"])
        check("recall.py brief --json: immune admitted", payload["immune"]["blocked"] is False)
        check("recall.py brief --json: exact match routes REPLAY and auto-fetches antecedent",
              payload["route"]["decision"] == "REPLAY" and len(payload["fetched"]) == 1,
              str(payload["route"]["decision"]))

        proc_part = subprocess.run(
            [sys.executable, str(SKILL / "recall.py"), "brief",
             "checkpoint integrity hippocampus scheduler compaction metrics", "--root", str(tmp), "--json"],
            input="", text=True, capture_output=True, check=True,
        )
        part_payload = json.loads(proc_part.stdout)
        check("recall.py brief --json: partial overlap routes PARTIAL and auto-fetches excerpts",
              part_payload["route"]["decision"] == "PARTIAL" and len(part_payload["fetched"]) >= 2,
              str(part_payload["route"]["decision"]))

        proc_txt = subprocess.run(
            [sys.executable, str(SKILL / "recall.py"), "brief",
             "checkpoint integrity hippocampus scheduler compaction metrics", "--root", str(tmp)],
            input="", text=True, capture_output=True, check=True,
        )
        check("recall.py brief text: renders VERIFY/COVENANT/ROUTE/FETCHED",
              all(k in proc_txt.stdout for k in ("VERIFY: PASS", "COVENANT:", "ROUTE: PARTIAL", "FETCHED EVIDENCE:")))

        subprocess.run(
            [sys.executable, str(SKILL / "dormancy.py"), "pause", "--confirm", "--root", str(tmp)],
            input="", text=True, capture_output=True, check=True,
        )
        proc_dorm = subprocess.run(
            [sys.executable, str(SKILL / "recall.py"), "brief",
             "checkpoint integrity", "--root", str(tmp), "--json"],
            input="", text=True, capture_output=True, check=True,
        )
        check("recall.py brief: respects dormancy pause", json.loads(proc_dorm.stdout)["dormant"] is True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_lazy_imports_and_accel():
    code = (
        "import sys; sys.path.insert(0, %r); "
        "import timechain, recall, recall_cli, enforce, router, ct_mcp, _accel; "
        "loaded = {m: (m in sys.modules) for m in ('mimetypes','argparse','learner','extractor','cphy','sqlite3','uuid')}; "
        "import json; print(json.dumps({'loaded': loaded, 'accel': _accel.backend_info()}))"
    ) % str(SKILL)
    proc = subprocess.run([sys.executable, "-c", code], input="", text=True, capture_output=True, check=True)
    data = json.loads(proc.stdout)
    loaded = data["loaded"]
    check("lazy imports: none of mimetypes/argparse/learner/extractor/cphy/sqlite3/uuid loaded on core import",
          not any(loaded.values()), str(loaded))
    check("_accel: reports stdlib backend cleanly with sumprod",
          data["accel"]["backend"] == "stdlib" and "sumprod" in data["accel"])


def test_sqlite_hippocampus_and_embeddings():
    tmp = Path(tempfile.mkdtemp(prefix="ct-hip-wal-"))
    try:
        tc = timechain.Timechain(tmp)
        tc.genesis(name="HipWALTest")
        emb = embed.get_embedder("hashing")
        for i in range(1, 15):
            txt = f"Ring {i}: wal index verification consensus witness{i % 4}"
            v = emb.embed(txt)
            tc.seal("turn", {
                "summary": txt,
                "labels": {
                    "keywords": ["wal", "index", "verification", f"witness{i % 4}"],
                    "entities": [f"node{i}"],
                    "embedding": v,
                    "embedding_fingerprint": emb.fingerprint,
                },
            })
        hp = hippocampus.Hippocampus(tmp, embedder=emb)
        b = hp.build()
        check("hippocampus SQLite: creates index.sqlite + meta.json",
              hp.db_path.exists() and hp.meta_path.exists() and b["indexed"] == 15)
        check("hippocampus SQLite: status reports backend=sqlite & not stale",
              hp.status()["backend"] == "sqlite" and hp.stale() is False)
        ids = hp.search("wal index witness2", query_embedding=emb.embed("wal index witness2"),
                        query_fingerprint=emb.fingerprint)
        check("hippocampus SQLite: search returns matching rings", 2 in ids and 6 in ids and 10 in ids)
        fetched = hp.fetch([2, 6, 10])
        check("hippocampus SQLite: O(k) fetch returns exact rings in order",
              [r["index"] for r in fetched] == [2, 6, 10])
        vecs = hp.get_embeddings([2, 6])
        orig2 = fetched[0]["payload"]["labels"]["embedding"]
        check("hippocampus SQLite: packed float64 embeddings bit-for-bit lossless",
              len(vecs) == 2 and list(vecs[2]) == orig2)

        # O(1) incremental update
        tc.seal("turn", {"summary": "Ring 15: unique_quasar_token incremental append"})
        u = hp.update()
        check("hippocampus SQLite: incremental update indexes new ring",
              (u["added"] == 1 or hp.stale() is False) and 15 in hp.search("unique_quasar_token"))

        # Legacy JSON read-only fallback compatibility
        hp._remove_db_files()
        hp.postings_path.write_text(json.dumps({"legacyterm": [2, 6]}), encoding="utf-8")
        hp.offsets_path.write_text(json.dumps({"2": 0}), encoding="utf-8")
        hp.lsh_path.write_text(json.dumps({}), encoding="utf-8")
        hp2 = hippocampus.Hippocampus(tmp)
        check("hippocampus fallback: reads legacy JSON postings when index.sqlite absent",
              hp2.search("legacyterm") == [2, 6])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_hook_prebrief_and_deferred_maintenance():
    tmp = Path(tempfile.mkdtemp(prefix="ct-prebrief-"))
    try:
        tc = timechain.Timechain(tmp)
        tc.genesis(name="PrebriefTest")
        for i in range(5):
            tc.seal("turn", {"summary": f"Turn {i}: verified checkpoint integrity and hippocampus offset fetch."})
        hippocampus.Hippocampus(tmp).build()

        env = dict(os.environ)
        env["CT_ENFORCE_ROOT"] = str(tmp)
        proc = subprocess.run(
            [sys.executable, str(SKILL / "enforce.py"), "user-prompt"],
            input=json.dumps({"prompt": "checkpoint integrity hippocampus offset fetch"}),
            text=True, capture_output=True, env=env, check=True,
        )
        hj = json.loads(proc.stdout)["hookSpecificOutput"]
        ctx = hj["additionalContext"]
        check("enforce user-prompt pre-brief: valid hook JSON with pre-turn route + evidence + covenant",
              hj["hookEventName"] == "UserPromptSubmit"
              and "[Pre-turn brief]" in ctx
              and "COVENANT:" in ctx
              and "ROUTE: REPLAY" in ctx
              and "EVIDENCE:" in ctx,
              ctx[:200])

        # Verify CT_HOOK_PREBRIEF=0 cleanly disables pre-brief
        env_off = dict(env, CT_HOOK_PREBRIEF="0")
        proc_off = subprocess.run(
            [sys.executable, str(SKILL / "enforce.py"), "user-prompt"],
            input=json.dumps({"prompt": "checkpoint integrity hippocampus offset fetch"}),
            text=True, capture_output=True, env=env_off, check=True,
        )
        ctx_off = json.loads(proc_off.stdout)["hookSpecificOutput"]["additionalContext"]
        check("enforce user-prompt pre-brief: CT_HOOK_PREBRIEF=0 disables pre-brief",
              "[Pre-turn brief]" not in ctx_off)

        # Deferred auto-maintenance + session-end drain
        import recall_cli
        # Artificially make meta.json > 50 rings behind head by setting head_index=-60
        meta_p = tmp / "chain" / "hippocampus" / "meta.json"
        m = json.loads(meta_p.read_text(encoding="utf-8"))
        m["head_index"] = -60
        meta_p.write_text(json.dumps(m), encoding="utf-8")

        old_defer = os.environ.get("CT_AUTOMAINT_DEFER")
        os.environ["CT_AUTOMAINT_DEFER"] = "1"
        try:
            did_deferred = recall_cli._auto_maintenance(tmp, allow_defer=True)
        finally:
            if old_defer is None:
                os.environ.pop("CT_AUTOMAINT_DEFER", None)
            else:
                os.environ["CT_AUTOMAINT_DEFER"] = old_defer
        due_p = tmp / "chain" / ".maint_due"
        check("auto_maintenance defer: queues .maint_due instead of blocking turn",
              did_deferred == [] and due_p.exists())

        proc_end = subprocess.run(
            [sys.executable, str(SKILL / "enforce.py"), "session-end"],
            input="{}", text=True, capture_output=True, env=env, check=True,
        )
        m_after = json.loads(meta_p.read_text(encoding="utf-8"))
        check("enforce session-end: drains deferred maintenance and updates hippocampus head",
              proc_end.stdout == "" and not due_p.exists() and m_after["head_index"] == 5)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_compound_verbs_audit_step_and_answer_seal_turn():
    tmp = Path(tempfile.mkdtemp(prefix="ct-compound-"))
    try:
        # 1. audit.py step (record + next in 1 call)
        repo_dir = tmp / "sample_repo"
        repo_dir.mkdir()
        (repo_dir / "alpha.py").write_text("def alpha_compute(x):\n    return x * 2 + 1\n", encoding="utf-8")
        (repo_dir / "beta.py").write_text("def beta_validate(y):\n    return y > 0\n", encoding="utf-8")
        task_root = tmp / "audit_chain"
        subprocess.run(
            [sys.executable, str(SKILL / "continuum.py"), "walk",
             "--path", str(repo_dir), "--objective", "test compound step",
             "--root", str(task_root)],
            input="", text=True, capture_output=True, check=True,
        )
        subprocess.run(
            [sys.executable, str(SKILL / "audit.py"), "open", "--root", str(task_root),
             "--objective", "test compound step"],
            input="", text=True, capture_output=True, check=True,
        )
        nxt = subprocess.run(
            [sys.executable, str(SKILL / "audit.py"), "next", "--root", str(task_root), "--batch-size", "1"],
            input="", text=True, capture_output=True, check=True,
        )
        import re as _re
        m_ring = _re.search(r"----- ring (\d+)\s+(\S+)", nxt.stdout)
        check("audit.py next: returns first unreviewed block", m_ring is not None)
        first_idx = int(m_ring.group(1))
        first_file = m_ring.group(2)
        sym = "alpha_compute" if "alpha" in first_file else "beta_validate"
        step = subprocess.run(
            [sys.executable, str(SKILL / "audit.py"), "step", "--root", str(task_root),
             "--block", str(first_idx), "--batch-size", "1",
             "--finding", f"{first_file}:L1-L2 — checked {sym} arithmetic and return contract cleanly."],
            input="", text=True, capture_output=True, check=True,
        )
        check("audit.py step: records deep review AND returns next unreviewed block in one call",
              "recorded review of 1 new block(s)" in step.stdout and "UNREVIEWED block(s)" in step.stdout,
              step.stdout[:240])

        # 2. recall.py answer --seal-turn
        ans_root = tmp / "ans_chain"
        tc = timechain.Timechain(ans_root)
        tc.genesis(name="AnswerSealTurn")
        tc.seal("turn", {"summary": "The release artifact checksum is sha256-9f8e7d6c and uses SQLite WAL."})
        head_before = tc._tail_ring()["index"]
        env_clean = dict(os.environ, CT_AUTO_SPROUT="0")
        proc_ans = subprocess.run(
            [sys.executable, str(SKILL / "recall.py"), "answer",
             "What checksum and index backend does the release artifact use?",
             "The release artifact checksum is sha256-9f8e7d6c and uses SQLite WAL.",
             "--used-rings", "1", "--root", str(ans_root), "--seal-turn"],
            input="", text=True, capture_output=True, env=env_clean, check=True,
        )
        head_after = tc._tail_ring()["index"]
        check("recall.py answer --seal-turn: verifies cited spans and seals turn ring in 1 call",
              "CITED" in proc_ans.stdout and head_after > head_before and tc.verify()[0],
              proc_ans.stdout[:240])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_ct_mcp_and_worker():
    tmp = Path(tempfile.mkdtemp(prefix="ct-mcp-"))
    try:
        tc = timechain.Timechain(tmp)
        tc.genesis(name="MCPTest")
        tc.seal("turn", {"summary": "Verified SQLite WAL hippocampus and persistent MCP stdio worker."})
        hippocampus.Hippocampus(tmp).build()

        # 1. MCP JSON-RPC 2.0 over stdio (NDJSON framing)
        mcp_reqs = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
             "params": {"name": "ct_brief", "arguments": {"root": str(tmp), "query": "SQLite WAL hippocampus"}}},
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call",
             "params": {"name": "ct_turn", "arguments": {
                 "root": str(tmp),
                 "input": "confirm MCP worker seal",
                 "summary": "Confirmed persistent warm stdio MCP worker seals grounded rings cleanly.",
             }}},
            {"jsonrpc": "2.0", "id": 5, "method": "tools/call",
             "params": {"name": "ct_verify", "arguments": {"root": str(tmp)}}},
        ]
        mcp_in = "\n".join(json.dumps(r) for r in mcp_reqs) + "\n"
        env_clean = dict(os.environ, CT_AUTO_SPROUT="0")
        proc_mcp = subprocess.run(
            [sys.executable, str(SKILL / "ct_mcp.py"), "--root", str(tmp)],
            input=mcp_in, text=True, capture_output=True, env=env_clean, check=True,
        )
        resps = [json.loads(ln) for ln in proc_mcp.stdout.splitlines() if ln.strip()]
        check("ct_mcp MCP: initialize + tools/list + brief + turn + verify return 5 valid JSON-RPC responses",
              len(resps) == 5 and resps[0]["result"]["serverInfo"]["name"] == "cypher-tempre"
              and len(resps[1]["result"]["tools"]) >= 9
              and json.loads(resps[2]["result"]["content"][0]["text"])["verify"]["ok"] is True
              and json.loads(resps[3]["result"]["content"][0]["text"])["head"] >= 2
              and json.loads(resps[4]["result"]["content"][0]["text"])["ok"] is True,
              str([r.get("id") for r in resps]))

        # 2. --worker NDJSON pipe mode
        w_reqs = [
            {"id": "a", "op": "ping"},
            {"id": "b", "op": "status", "args": {"root": str(tmp)}},
            {"id": "c", "op": "fetch", "args": {"root": str(tmp), "ids": [1, 2]}},
        ]
        w_in = "\n".join(json.dumps(r) for r in w_reqs) + "\n"
        proc_w = subprocess.run(
            [sys.executable, str(SKILL / "ct_mcp.py"), "--worker", "--root", str(tmp)],
            input=w_in, text=True, capture_output=True, check=True,
        )
        w_resps = [json.loads(ln) for ln in proc_w.stdout.splitlines() if ln.strip()]
        check("ct_mcp --worker: ping + status + fetch succeed cleanly",
              len(w_resps) == 3 and all(r["ok"] for r in w_resps)
              and w_resps[2]["result"]["fetched"] == [1, 2])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_bundle_py_parity_and_skill_md():
    py_files = [
        "_accel.py", "almanac.py", "audit.py", "calibrators.py", "cambium.py",
        "ct_mcp.py", "dormancy.py", "dream.py", "embed.py", "enforce.py", "faculties.py",
        "guard.py", "hippocampus.py", "immune.py", "modality_ops.py", "policy.py", "poq.py",
        "pretool.py", "recall.py", "recall_cli.py", "registry_store.py",
        "replay.py", "router.py", "telemetry.py", "timechain.py",
    ]
    for f in py_files:
        ref_bytes = (SKILL / f).read_bytes()
        ok = all((b / f).exists() and (b / f).read_bytes() == ref_bytes for b in BUNDLES[1:])
        check(f"bundle parity: {f} identical across all 5 bundles", ok)
    hook_ref = (SKILL / "pre_tool_hook.sh").read_bytes()
    check("bundle parity: pre_tool_hook.sh identical across all 5 bundles",
          all((b / "pre_tool_hook.sh").exists() and (b / "pre_tool_hook.sh").read_bytes() == hook_ref for b in BUNDLES[1:]))
    pack_ref = (SKILL / "packs" / "alignment-pack.json").read_bytes()
    check("bundle parity: packs/alignment-pack.json identical across all 5 bundles",
          all((b / "packs" / "alignment-pack.json").exists() and (b / "packs" / "alignment-pack.json").read_bytes() == pack_ref for b in BUNDLES[1:]))
    mem_pack_ref = (SKILL / "packs" / "memory-recall-v1.json").read_bytes()
    check("bundle parity: packs/memory-recall-v1.json identical across all 5 bundles",
          all((b / "packs" / "memory-recall-v1.json").exists() and (b / "packs" / "memory-recall-v1.json").read_bytes() == mem_pack_ref for b in BUNDLES[1:]))
    ref_skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    for b in BUNDLES[1:]:
        name = b.parent.name
        text = (b / "SKILL.md").read_text(encoding="utf-8")
        if name == "codex":
            # Codex differs strictly by its one documented shell-permission frontmatter line.
            stripped = "\n".join(ln for ln in text.splitlines() if not ln.startswith('  - "shell —')) + "\n"
            check("codex: SKILL.md matches canonical aside from shell permission line", stripped == ref_skill)
        else:
            check(f"{name}: SKILL.md byte-identical to canonical claude bundle", text == ref_skill)


def test_hippocampus_json_fallback_without_sqlite():
    import hippocampus as hip_mod
    tmp = Path(tempfile.mkdtemp(prefix="ct-nosqlite-"))
    prev = hip_mod._SQLITE_OK
    try:
        hip_mod._SQLITE_OK = False
        tc = timechain.Timechain(tmp)
        tc.genesis(name="NoSqliteTest")
        tc.seal("turn", {"summary": "Pyodide fallback stores orbital telemetry without sqlite3",
                         "labels": {"keywords": ["pyodide", "orbital", "telemetry"], "entities": ["WASM"]}})
        h = hip_mod.Hippocampus(tmp)
        b = h.build()
        st1 = h.status()
        check("hippocampus no-sqlite build uses JSON backend",
              b["indexed"] == 2 and st1["backend"] == "json" and not h.db_path.exists()
              and h.postings_path.exists() and h.offsets_path.exists(),
              str(st1))
        tc.seal("turn", {"summary": "Incremental JSON update adds quantum diffraction ring",
                         "labels": {"keywords": ["quantum", "diffraction"], "entities": []}})
        u = h.ensure_current()
        ids = h.search("quantum diffraction")
        fetched = h.fetch(ids)
        check("hippocampus no-sqlite incremental update + search + fetch work cleanly",
              u.get("added") == 1 and ids == [2] and len(fetched) == 1 and fetched[0]["index"] == 2,
              f"u={u}, ids={ids}")
    finally:
        hip_mod._SQLITE_OK = prev
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    print("cypher-tempre lossless fast-path regressions")
    test_embed_equivalence()
    test_registry_cache_invalidation_same_size()
    test_almanac_and_guard_exact_equivalence()
    test_prefix_receipt_tamper_detection()
    test_first_ring_and_brief()
    test_lazy_imports_and_accel()
    test_sqlite_hippocampus_and_embeddings()
    test_hippocampus_json_fallback_without_sqlite()
    test_hook_prebrief_and_deferred_maintenance()
    test_compound_verbs_audit_step_and_answer_seal_turn()
    test_ct_mcp_and_worker()
    test_bundle_py_parity_and_skill_md()
    failed = [(n, d) for n, ok, d in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(failed)} passed, {len(failed)} failed")
    if failed:
        for n, d in failed:
            print(f"  FAILED: {n}  {d}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
