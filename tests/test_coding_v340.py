#!/usr/bin/env python3
"""Tests for Cypher Tempre Genesis v3.40.0 Terminal & Coding 18-Faculty Suite.

Covers:
1. All 18 native stdlib coding operators (C01-C18) wired via coding_senses.CODING_PACK_OPS -> modality_ops.PACK_OPS.
2. Workspace/AST/interface/binary/image/proof/MusicXML/artifact-parity/presubmit-gate analyzers.
3. Hash-verified packs/terminal-coding-v1.json, clean import, and capability-aware dedup
   (frame-only stubs never shadow live executable pack ops; exact-name duplicates still skip).
4. modality_ops op-error telemetry (op_error_stats / reset_op_errors) remaining fail-open.
5. cambium._validate_op_signature() & propose_op() static AST contract checks (zero exec).
6. chronosynaptic collapse_explicit_notes(..., require_evidence=True) hard-vetoing rationalizations
   or missing probes while allowing verified multi-perspective collapses.
7. doctor.py op_contracts health check (OK on clean state, WARN on broken active op).
8. Bundle parity (coding_senses.py, packs/terminal-coding-v1.json, VERSION=3.40.0) & static
   security safety (no dynamic exec/eval/compile/subprocess) across all 5 runtime bundles.
"""
from __future__ import annotations

import json
import os
import re
import struct
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SKILL = REPO / "skills" / "claude" / "cypher-tempre-self-model"
BUNDLES = [REPO / "skills" / r / "cypher-tempre-self-model" for r in ("claude", "codex", "hermes", "nanoclaw", "openclaw")]
sys.path.insert(0, str(SKILL))

import cambium  # noqa: E402
import chronosynaptic  # noqa: E402
import coding_senses as cs  # noqa: E402
import doctor  # noqa: E402
import faculties  # noqa: E402
import modality_ops as mo  # noqa: E402
import timechain as tcmod  # noqa: E402

PASS = 0
FAIL = 0


def check(label: str, cond: bool, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  PASS  {label}")
    else:
        FAIL += 1
        print(f"  FAIL  {label}" + (f" :: {detail}" if detail else ""))


def main() -> int:
    print("=== v3.40.0 Terminal & Coding 18-Faculty Test Suite ===")

    # 1. Verify all 18 CODING_PACK_OPS wired into modality_ops.PACK_OPS
    check("18 CODING_PACK_OPS registered in modality_ops.PACK_OPS",
          len(cs.CODING_PACK_OPS) == 18 and all(k in mo.PACK_OPS and mo.has_live_op(k) for k in cs.CODING_PACK_OPS))

    mo.reset_op_errors()
    for name in cs.CODING_PACK_OPS:
        r = mo.run_for(name, "Verify /app/out.json must not fail with <= 0.01 error; exit=0", "")
        if not isinstance(r, dict):
            check(f"op {name} returns dict", False, str(type(r)))
    check("All 18 CODING_PACK_OPS run cleanly via run_for() with 0 op errors",
          len(mo.op_error_stats()) == 0, str(mo.op_error_stats()))

    with tempfile.TemporaryDirectory() as tmp:
        td = Path(tmp)

        # 2. C01 Spec-Contract Atomizer & Proof Ledger
        spec = (
            "- Output MUST be saved to `/app/result.json` with <= 0.001 error.\n"
            "- Do not leak private symbols in sourcemaps.\n"
            "- Must pass exact RGB==0 pixel comparison.\n"
        )
        ledger_p = td / "contract.json"
        led = cs.spec_contract_atomize(spec, out_ledger=str(ledger_p), task_name="demo")
        check("C01 atomizes clauses, paths, bounds, and negative constraints",
              led["total_clauses"] >= 3 and "/app/result.json" in led["paths"], str(led))
        rec = cs.spec_contract_record_proof(str(ledger_p), "ALL", proof_cmd="pytest -q", exit_code=0, excerpt="3 passed")
        check("C01 spec_contract_record_proof marks clauses PROVEN on exit 0",
              rec["status"] == "PROVEN" and rec["unproven_remaining"] == 0, str(rec))

        # 3. C02 Unused-Schema Census
        ws = td / "ws"
        ws.mkdir()
        (ws / "config.json").write_text(json.dumps({"used_key": 1, "hidden_secret_knob": 42}), encoding="utf-8")
        (ws / "unused_table.csv").write_text("col_alpha,col_beta\n1,2\n", encoding="utf-8")
        (ws / "app.py").write_text("import json\ncfg = json.load(open('config.json'))\nprint(cfg['used_key'])\n", encoding="utf-8")
        census = cs.unused_schema_census(str(ws))
        check("C02 flags unreferenced data file and unreferenced schema key",
              "unused_table.csv" in census["unreferenced_data_files"]
              and "hidden_secret_knob" in census["unreferenced_schema_keys"].get("config.json", []),
              str(census))

        # 4. C03 Code AST X-Ray
        bad_py = td / "bad.py"
        bad_py.write_text(
            "import forbidden_mod\n"
            "def f(s, xs=[]):\n"
            "    idx = s.find(':')\n"
            "    a = s[:s.find(':')]\n"
            "    return s[:idx], a\n",
            encoding="utf-8",
        )
        xr = cs.code_ast_xray([str(bad_py)], forbidden_imports={"forbidden_mod"})
        codes = {f["code"] for f in xr["findings"]}
        check("C03 catches NEGATIVE_FIND_SLICE, UNGUARDED_FIND_VAR, FORBIDDEN_IMPORT, MUTABLE_DEFAULT",
              {"NEGATIVE_FIND_SLICE", "UNGUARDED_FIND_VAR", "FORBIDDEN_IMPORT", "MUTABLE_DEFAULT"}.issubset(codes),
              str(codes))

        # 5. C04 Legacy-Interface & Hook Preservation Diff
        before_py = "class Engine:\n    def __init__(self):\n        self._hook = None\n    def _step_post(self, x):\n        return x\n"
        after_bad = "class Engine:\n    def __init__(self):\n        self.state = 0\n"
        after_good = "class Engine:\n    def __init__(self):\n        self._hook = None\n        self.state = 0\n    def _step_post(self, x):\n        return x\n"
        d_bad = cs.legacy_interface_preservation_diff(before_py, after_bad)
        d_good = cs.legacy_interface_preservation_diff(before_py, after_good)
        check("C04 flags dropped internal method & self attribute on refactor",
              not d_bad["passed"] and "Engine._step_post" in d_bad["dropped_methods"]
              and "Engine.self._hook" in d_bad["dropped_self_attributes"], str(d_bad))
        check("C04 passes when starter methods and hooks are preserved", d_good["passed"], str(d_good))

        # 6. C05 Binary/Firmware Forensics (synthetic PE with oversized high-entropy .reloc)
        pe_buf = bytearray(0x200 + 20000)
        pe_buf[0:2] = b"MZ"
        struct.pack_into("<I", pe_buf, 0x3C, 0x80)
        pe_buf[0x80:0x84] = b"PE\x00\x00"
        struct.pack_into("<H", pe_buf, 0x80 + 6, 1)    # 1 section
        struct.pack_into("<H", pe_buf, 0x80 + 20, 0)   # opt header size 0
        sec_off = 0x80 + 24
        pe_buf[sec_off : sec_off + 8] = b".reloc\x00\x00"
        struct.pack_into("<IIII", pe_buf, sec_off + 8, 20000, 0x1000, 20000, 0x200)
        pe_buf[0x200 : 0x200 + 20000] = bytes((i * 131 + 17) & 0xFF for i in range(20000))
        pe_path = td / "sample.efi"
        pe_path.write_bytes(bytes(pe_buf))
        bf = cs.binary_firmware_forensics(str(pe_path))
        check("C05 parses PE/COFF and flags anomalous oversized high-entropy .reloc",
              bf["format"] == "PE/COFF" and any("ANOMALOUS_RELOC_SIZE" in a for a in bf["anomalies"]), str(bf))

        # 7. C06 Exact-Zero Image Diff (pure-stdlib PPM P6) + Web DOM audit
        ppm_a = td / "a.ppm"
        ppm_b = td / "b.ppm"
        ppm_c = td / "c.ppm"
        ppm_a.write_bytes(b"P6 2 1 255\n" + bytes([10, 20, 30, 40, 50, 60]))
        ppm_b.write_bytes(b"P6 2 1 255\n" + bytes([10, 20, 30, 40, 50, 60]))
        ppm_c.write_bytes(b"P6 2 1 255\n" + bytes([10, 20, 30, 41, 50, 60]))
        id_eq = cs.exact_image_diff_audit(str(ppm_a), str(ppm_b))
        id_ne = cs.exact_image_diff_audit(str(ppm_a), str(ppm_c))
        check("C06 exact_image_diff_audit distinguishes bit-exact (L1=0) vs 1-LSB drift",
              id_eq["bit_exact"] and id_eq["exact_0_pct"] == 100.0 and not id_ne["bit_exact"] and id_ne["total_l1"] == 1,
              f"{id_eq} / {id_ne}")

        dom_dir = td / "dist"
        dom_dir.mkdir()
        (dom_dir / "index.html").write_text('<div data-testid="submit-btn">Go</div>', encoding="utf-8")
        dom_ok = cs.web_dom_and_bundle_audit(str(dom_dir), required_testids=["submit-btn"], forbidden_leaks=["SECRET_KEY"])
        dom_miss = cs.web_dom_and_bundle_audit(str(dom_dir), required_testids=["missing-btn"])
        check("C06 web_dom_and_bundle_audit verifies data-testid and leak absence",
              dom_ok["passed"] and not dom_miss["passed"] and "missing-btn" in dom_miss["missing_testids"])

        # 8. C10 Artifact Parity & C11 Pre-Submit Hard-Veto Gate
        good_art = td / "out.bin"
        good_art.write_bytes(b"hello")
        os.chmod(good_art, 0o644)
        bad_mode = td / "secret.bin"
        bad_mode.write_bytes(b"x")
        os.chmod(bad_mode, 0o600)
        sym_art = td / "link.bin"
        os.symlink(good_art, sym_art)
        par_ok = cs.artifact_parity_audit([str(good_art)])
        par_bad = cs.artifact_parity_audit([str(bad_mode), str(sym_art)])
        check("C10 artifact_parity_audit passes 0644 regular file and flags 0600 + symlink",
              par_ok["passed"] and not par_bad["passed"] and len(par_bad["issues"]) == 2, str(par_bad))

        fork_rat = td / "fork_rat.json"
        fork_rat.write_text(json.dumps({
            "query": "pre-submit",
            "perspectives": [
                {"name": "a", "score": 210, "summary": "Looks close enough and probably won't be tested."},
                {"name": "b", "score": 205, "summary": "Minor edge case, should be fine."},
            ],
        }), encoding="utf-8")
        fork_ok = td / "fork_ok.json"
        fork_ok.write_text(json.dumps({
            "query": "pre-submit",
            "executed_probes": ["pytest -q -> exit=0 (12/12)"],
            "perspectives": [
                {"name": "builder", "score": 235, "summary": "All clauses verified, exit=0, passed 12/12, L1=0."},
                {"name": "adversary", "score": 220, "summary": "Checked edge cases and privdrop parity; zero regressions found."},
            ],
        }), encoding="utf-8")
        gate_veto = cs.presubmit_hard_veto_gate(ledger_path=str(ledger_p), fork_json_path=str(fork_rat))
        gate_clear = cs.presubmit_hard_veto_gate(ledger_path=str(ledger_p), fork_json_path=str(fork_ok), expected_paths=[str(good_art)])
        check("C11 presubmit_hard_veto_gate VETOes rationalized fork without probes",
              gate_veto["decision"] == "VETO" and any("RATIONALIZATION" in v for v in gate_veto["vetoes"]), str(gate_veto))
        check("C11 presubmit_hard_veto_gate CLEARs verified ledger + probe fork + parity artifacts",
              gate_clear["decision"] == "CLEAR", str(gate_clear))

        # 9. C15 Numerical Convergence & AIC/BIC, C16 Formal Proof, C17 MusicXML
        num = cs.numerical_interior_and_convergence_audit([0.0, 0.1, 0.2, 1.5, 1.6, 1.7, 0.2, 0.1, 0.0], trim=3, lower_bound=1.0, grid_errors=[(10, 0.1), (20, 0.025)])
        bic = cs.aic_bic_model_comparison(rss_a=10.0, k_a=3, rss_b=0.5, k_b=5, n=50)
        check("C15 interior margin + 2nd-order convergence + BIC selection",
              num["passed"] and num["convergence_orders"] == [2.0] and bic["winner"] == "B", f"{num} / {bic}")

        prf_bad = td / "bad.lean"
        prf_bad.write_text("theorem foo : True := by sorry\n", encoding="utf-8")
        prf_ok = td / "ok.lean"
        prf_ok.write_text("-- comment mentioning sorry ignored\ntheorem foo : True := by trivial\n", encoding="utf-8")
        check("C16 formal_proof_completeness_audit catches active sorry and ignores commented sorry",
              not cs.formal_proof_completeness_audit(str(prf_bad))["passed"]
              and cs.formal_proof_completeness_audit(str(prf_ok))["passed"])

        mxml = td / "satb.musicxml"
        part_xml = "".join(
            f'<part id="P{i}"><measure number="1"><attributes><divisions>1</divisions>'
            f'<time><beats>4</beats><beat-type>4</beat-type></time></attributes>'
            f'<note><duration>4</duration></note></measure></part>'
            for i in range(1, 5)
        )
        mxml.write_text(f"<score-partwise>{part_xml}</score-partwise>", encoding="utf-8")
        mx = cs.musicxml_satb_audit(str(mxml))
        check("C17 musicxml_satb_audit verifies 4-part beat totals", mx["passed"] and mx["parts"] == 4, str(mx))

        # 10. Pack hash, clean import, and capability-aware dedup
        pack_path = SKILL / "packs" / "terminal-coding-v1.json"
        pack = json.loads(pack_path.read_text(encoding="utf-8"))
        check("packs/terminal-coding-v1.json has 18 faculties and valid pack_sha256",
              len(pack["faculties"]) == 18 and faculties.pack_hash(pack) == pack["pack_sha256"])

        import shutil
        chain_root = td / "chain_inst"
        shutil.copytree(SKILL / "registry", chain_root / "registry")
        tc = tcmod.Timechain(chain_root)
        tc.genesis(name="CodingTestAgent", covenant=["love"])

        # Pre-seed a dead frame-only stub with high lexical overlap against C03 to verify capability-aware dedup!
        stub = {
            "id": 1001,
            "kind": "sense",
            "name": "Static Code Footgun X-Ray Stub",
            "function": "Run language-aware AST and static scans over modified Python, Shell, JS/TS, and C/C++ files to catch unguarded .find()/.indexOf() negative slices and footguns.",
            "category": "coding",
            "status": "active",
            "recurrence": 3,
            "seed_terms": ["ast", "find", "slice", "footgun", "xray"],
            "effect": {"type": "frame", "hint": "stub only"},
        }
        grown_data = cambium.load_grown(chain_root)
        grown_data.setdefault("senses", []).append(stub)
        cambium.save_grown(chain_root, grown_data)

        rep1 = faculties.import_pack(chain_root, pack)
        check("Capability-aware dedup imports all 18 executable coding faculties despite dead lexical stub",
              len(rep1["imported"]) == 18 and not rep1["blocked"], str(rep1))
        rep2 = faculties.import_pack(chain_root, pack)
        check("Re-importing exact same pack skips all 18 via exact_name_exists",
              len(rep2["imported"]) == 0 and len(rep2["skipped_covered"]) == 18, str(rep2))

        # 11. modality_ops op-error telemetry (fail-open + visible recording)
        mo.reset_op_errors()
        mo._ACTIVE_OPS["__test_broken_v340__"] = lambda only_one_arg: {"ok": True}
        try:
            r_broken = mo.run_for("__test_broken_v340__", "t", "c")
            errs = mo.op_error_stats()
            check("modality_ops.run_for stays fail-open while recording TypeError in op_error_stats()",
                  r_broken is None and "__test_broken_v340__" in errs and "TypeError" in errs["__test_broken_v340__"]["last_error"],
                  str(errs))

            # 12. doctor.py op_contracts detects broken active op
            doc_bad = {c["check"]: c for c in doctor.run_checks(chain_root)}
            check("doctor.py op_contracts reports WARN when active op breaks (text, context) contract",
                  doc_bad["op_contracts"]["status"] == "WARN", str(doc_bad.get("op_contracts")))
        finally:
            mo._ACTIVE_OPS.pop("__test_broken_v340__", None)
            mo.reset_op_errors()

        doc_ok = {c["check"]: c for c in doctor.run_checks(chain_root)}
        check("doctor.py op_contracts reports OK on clean install",
              doc_ok["op_contracts"]["status"] == "OK", str(doc_ok.get("op_contracts")))

        # 13. cambium._validate_op_signature & propose_op static AST check
        v_good = cambium._validate_op_signature("def my_op(text, context=''):\n    return {'ok': True}\n")
        v_bad = cambium._validate_op_signature("def bad_op(single_arg):\n    return {'ok': True}\n")
        v_syn = cambium._validate_op_signature("def broken(:\n")
        check("cambium._validate_op_signature accepts (text, context='') and rejects 1-arg / SyntaxError",
              v_good["valid"] and not v_bad["valid"] and not v_syn["valid"], f"{v_good} / {v_bad} / {v_syn}")

        prop_res, _ = cambium.propose_op(chain_root, "TestSigCheck", "def bad_op(x): return {}", kind="sense")
        check("cambium.propose_op attaches signature_check metadata without executing code",
              prop_res["ok"] and prop_res["signature_check"]["valid"] is False, str(prop_res))

        # 14. chronosynaptic collapse_explicit_notes --require-evidence gate
        ctree = chronosynaptic.ChronosynapticTree(chain_root)
        vetoed_rat = False
        try:
            ctree.collapse_explicit_notes(json.loads(fork_rat.read_text(encoding="utf-8")), require_evidence=True)
        except ValueError as exc:
            vetoed_rat = "rationalization" in str(exc).lower()
        check("chronosynaptic require_evidence hard-vetoes rationalization phrases", vetoed_rat)

        vetoed_noprobe = False
        try:
            ctree.collapse_explicit_notes({
                "query": "pre-submit",
                "perspectives": [
                    {"name": "a", "score": 210, "summary": "Looks complete based on reading the code."},
                    {"name": "b", "score": 205, "summary": "I agree the logic appears sound."},
                ],
            }, require_evidence=True)
        except ValueError as exc:
            vetoed_noprobe = "executed_probes" in str(exc)
        check("chronosynaptic require_evidence hard-vetoes prose-only fork lacking executed probes", vetoed_noprobe)

        res_ok, ring_ok = ctree.collapse_explicit_notes(json.loads(fork_ok.read_text(encoding="utf-8")), require_evidence=True, do_seal=True)
        check("chronosynaptic require_evidence seals verified 2-perspective probe fork cleanly",
              ring_ok is not None and isinstance(res_ok, dict), str(ring_ok))

    # 15. Bundle parity & static security safety across all 5 runtimes
    ref_pack = (SKILL / "packs" / "terminal-coding-v1.json").read_bytes()
    ref_root_pack = (REPO / "packs" / "terminal-coding-v1.json").read_bytes()
    ref_cs = (SKILL / "coding_senses.py").read_bytes()
    ref_ver = (SKILL / "VERSION").read_text(encoding="utf-8").strip()
    root_ver = (REPO / "VERSION").read_text(encoding="utf-8").strip()

    check("VERSION == 3.40.0 in repo root and across all 5 bundles",
          ref_ver == "3.40.0" and root_ver == "3.40.0"
          and all((b / "VERSION").read_text(encoding="utf-8").strip() == "3.40.0" for b in BUNDLES))
    check("coding_senses.py & packs/terminal-coding-v1.json identical across all 5 bundles + repo packs/",
          ref_pack == ref_root_pack
          and all((b / "coding_senses.py").read_bytes() == ref_cs for b in BUNDLES)
          and all((b / "packs" / "terminal-coding-v1.json").read_bytes() == ref_pack for b in BUNDLES))

    # Static security assertion: zero dynamic exec/eval/compile or subprocess in coding_senses.py across all 5 bundles
    sec_rx = re.compile(r"(?<![\w.])(?:exec|eval|compile)\s*\(|\bsubprocess\b|\bos\.system\b")
    sec_hits = [str(b / "coding_senses.py") for b in BUNDLES if sec_rx.search((b / "coding_senses.py").read_text(encoding="utf-8"))]
    check("Zero exec/eval/compile/subprocess/os.system in coding_senses.py across all 5 bundles",
          len(sec_hits) == 0, str(sec_hits))

    print(f"\n=== RESULT: {PASS} passed, {FAIL} failed ===")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
