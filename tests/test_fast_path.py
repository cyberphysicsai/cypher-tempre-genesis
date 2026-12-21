#!/usr/bin/env python3
"""Regressions verifying that every fast-path optimization is mathematically
lossless, cryptographically sound, and synced across all five runtime bundles."""

from __future__ import annotations

import json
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
        check("recall.py brief --json: Ring 0 covenant present", "loving" in payload["covenant"])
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


def test_bundle_py_parity_and_untouched_skill_md():
    py_files = [
        "almanac.py", "cambium.py", "embed.py", "guard.py", "immune.py",
        "poq.py", "recall.py", "recall_cli.py", "registry_store.py",
        "router.py", "timechain.py",
    ]
    for f in py_files:
        ref_bytes = (SKILL / f).read_bytes()
        ok = all((b / f).read_bytes() == ref_bytes for b in BUNDLES[1:])
        check(f"bundle parity: {f} identical across all 5 bundles", ok)
    for b in BUNDLES:
        rel = b.relative_to(REPO) / "SKILL.md"
        main_bytes = subprocess.check_output(["git", "-C", str(REPO), "show", f"main:{rel}"])
        check(f"{b.parent.name}: SKILL.md byte-identical to main", (b / "SKILL.md").read_bytes() == main_bytes)


def main():
    print("cypher-tempre lossless fast-path regressions")
    test_embed_equivalence()
    test_registry_cache_invalidation_same_size()
    test_almanac_and_guard_exact_equivalence()
    test_prefix_receipt_tamper_detection()
    test_first_ring_and_brief()
    test_bundle_py_parity_and_untouched_skill_md()
    failed = [(n, d) for n, ok, d in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(failed)} passed, {len(failed)} failed")
    if failed:
        for n, d in failed:
            print(f"  FAILED: {n}  {d}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
