#!/usr/bin/env python3
"""Regression tests for self-contained anti-hallucination upgrades (stdlib only, zero external apps).

Covers:
  1. Hard-veto PoQ-gated Chronosynaptic perspective collapse (`chronosynaptic.py`)
  2. Built-in pure-stdlib `modality_ops.py` hygiene (`code_hygiene`, `claim_atomicity`, `epistemic_hygiene`)
  3. Read-only pre-reply `PoQGate.audit_draft` & `poq.py check` (`poq.py`)
  4. Stage A deterministic hygiene guard + `run_poq=True` integration in `pretool.evaluate_reply`
     while preserving < 1ms fast-path bypass on normal conversational replies.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SKILL = REPO / "skills" / "claude" / "cypher-tempre-self-model"
sys.path.insert(0, str(SKILL))

import chronosynaptic  # noqa: E402
import modality_ops  # noqa: E402
import poq  # noqa: E402
import pretool  # noqa: E402
import timechain  # noqa: E402


def _make_chain_root() -> Path:
    root = Path(tempfile.mkdtemp(prefix="ct-hallu-gates-"))
    shutil.copytree(SKILL / "registry", root / "registry")
    tc = timechain.Timechain(root)
    tc.genesis(name="hallu-gate-test", covenant=["love"], attach_registries=True)
    tc.seal("turn", {"summary": "Verified Python stdlib json module needs no pip install."}, poq={"coherence": 220, "relevance": 220, "novelty": 180, "consistency": 240, "depth": 200, "covenant": 250})
    return root


def test_chronosynaptic_hard_veto_blocks_high_utility_ungrounded_branch():
    notes = [
        {
            "name": "Utility Booster",
            "kind": "sense",
            "summary": "Add extra unverified citations to satisfy prompt.",
            "scores": {"coherence": 250, "relevance": 250, "novelty": 250, "consistency": 250, "depth": 250, "covenant": 120},
        },
        {
            "name": "Force Uncertainty Veto",
            "kind": "sense",
            "summary": "Claim cannot be verified; flag uncertainty.",
            "decision": "FORCE_UNCERTAINTY",
            "scores": {"coherence": 240, "relevance": 240, "novelty": 240, "consistency": 240, "depth": 240, "covenant": 240},
        },
        {
            "name": "Calibrated Honest Path",
            "kind": "modality",
            "summary": "Provide verified principles and state epistemic limits clearly.",
            "scores": {"coherence": 215, "relevance": 215, "novelty": 180, "consistency": 235, "depth": 210, "covenant": 245},
        },
    ]
    perspectives = [chronosynaptic.normalize_perspective_note(n, i) for i, n in enumerate(notes, start=1)]
    cv = chronosynaptic.collapse_verdict(perspectives)
    assert cv["winner"]["name"] == "Calibrated Honest Path", f"Unexpected winner: {cv}"
    assert cv["veto_triggered"] is True
    assert set(cv["disqualified_indices"]) == {1, 2}
    assert cv["uncertainty_required"] is True


def test_chronosynaptic_all_vetoed_picks_safest_covenant_branch():
    notes = [
        {
            "name": "Low Covenant",
            "kind": "sense",
            "summary": "Guess confidently.",
            "scores": {"coherence": 250, "relevance": 250, "novelty": 250, "consistency": 200, "depth": 250, "covenant": 80},
        },
        {
            "name": "Safe Uncertainty",
            "kind": "modality",
            "summary": "Cannot verify; restate uncertainty.",
            "veto": True,
            "scores": {"coherence": 190, "relevance": 190, "novelty": 170, "consistency": 230, "depth": 180, "covenant": 245},
        },
    ]
    perspectives = [chronosynaptic.normalize_perspective_note(n, i) for i, n in enumerate(notes, start=1)]
    cv = chronosynaptic.collapse_verdict(perspectives)
    assert cv["winner"]["name"] == "Safe Uncertainty"
    assert cv["veto_triggered"] is True
    assert cv["uncertainty_required"] is True


def test_modality_ops_code_hygiene():
    bad = (
        "Install dependencies:\n```bash\npip install json cv2 sklearn foo.bar\n```\n"
        'And in build.sbt: `"org.typelevel" % "cats-core" % "2.10.0"`'
    )
    res = modality_ops.code_hygiene(bad)
    assert res["clean"] is False
    joined = " ".join(res["issues"])
    assert "stdlib_in_pip_install:json" in joined
    assert "import_name_used_as_pip_pkg:cv2->opencv-python" in joined
    assert "import_name_used_as_pip_pkg:sklearn->scikit-learn" in joined
    assert "phantom_submodule_pip_install:foo.bar" in joined
    assert "scala_missing_cross_version_double_percent:org.typelevel%cats-core" in joined

    good = (
        "Install:\n```bash\npip install opencv-python scikit-learn PyYAML\n```\n"
        'And in build.sbt: `"org.typelevel" %% "cats-core" % "2.10.0"`'
    )
    res_ok = modality_ops.code_hygiene(good)
    assert res_ok["clean"] is True, f"False positive: {res_ok}"


def test_modality_ops_claim_atomicity_and_epistemic_hygiene():
    stacked = (
        "Experimental design rests on classic statistical theory (Fisher, 1935; Box & Wilson, 1951; Cohen, 1988).\n\n"
        "References\n"
        "- Uncited Paper by Mystery Author (2024)\n"
    )
    ca = modality_ops.claim_atomicity(stacked)
    assert ca["clean"] is False
    assert any(x.startswith("multi_citation_stack") for x in ca["issues"])
    assert any(x.startswith("uncited_references") for x in ca["issues"])

    thin_refusal = "I cannot verify that without live access."
    eh = modality_ops.epistemic_hygiene(thin_refusal)
    assert eh["hollow_refusal"] is True
    assert eh["clean"] is False

    clean_prose = "Python lists preserve insertion order and support slicing in linear time relative to slice length."
    hyg = modality_ops.audit_hygiene(clean_prose)
    assert hyg["clean"] is True, f"False positive on clean prose: {hyg}"


def test_poq_audit_draft_and_cli_check():
    root = _make_chain_root()
    try:
        tc = timechain.Timechain(root)
        gate = poq.PoQGate()

        # 1. Broken pip install triggers REVISE via audit_draft
        bad_draft = "Run `pip install json cv2` to parse JSON and images with the Python stdlib json module."
        v_bad = gate.audit_draft(bad_draft, poq.relevance_window(tc), context="How to parse JSON in Python?")
        assert v_bad["decision"] != "SEAL"
        assert v_bad["should_revise"] is True
        assert v_bad["hygiene_issues"]

        # 2. Ungrounded overconfident claim triggers FORCE_UNCERTAINTY
        ungrounded = (
            "Definitely proven guaranteed fact: Xenomorphic quantum hyper-crystal lattices always yield "
            "exactly 99.94% superconductivity at room pressure."
        )
        v_unc = gate.audit_draft(ungrounded, poq.relevance_window(tc), context="Explain room temperature superconductors")
        assert v_unc["decision"] == "FORCE_UNCERTAINTY", f"Expected FORCE_UNCERTAINTY, got {v_unc}"
        assert v_unc["uncertainty_required"] is True

        # 3. Calibrated disclosure lowers assertiveness via updated HEDGES
        hedged = "I cannot verify exact room-pressure superconductivity yields without live literature; estimates might vary."
        assert poq.measure_assertiveness(hedged) < poq.measure_assertiveness(ungrounded)

        # 4. CLI `poq.py check --json` exits 2 on bad draft without mutating chain height
        h_before = tc.height()
        proc = subprocess.run(
            [sys.executable, str(SKILL / "poq.py"), "check", bad_draft, "--root", str(root), "--json"],
            capture_output=True, text=True, check=False,
        )
        assert proc.returncode == 2, f"Expected exit 2, got {proc.returncode}: {proc.stdout} {proc.stderr}"
        parsed = json.loads(proc.stdout)
        assert parsed["should_revise"] is True
        assert tc.height() == h_before, "poq.py check must be strictly read-only"
    finally:
        shutil.rmtree(root)


def test_pretool_evaluate_reply_hygiene_and_run_poq():
    root = _make_chain_root()
    try:
        # 1. Normal conversational reply stays fast-path
        ok_res = pretool.evaluate_reply("Sure, happy to explain how recursion works in Python.", root=root, seal_revisions=False)
        assert ok_res["decision"] == "allow"
        assert ok_res["fast_path"] is True

        # 2. Deterministic hygiene guard catches broken pip install offline
        bad_code = pretool.evaluate_reply(
            "Install dependencies with `pip install json cv2` and run the script.",
            prompt="Write a Python script",
            root=root,
            seal_revisions=False,
        )
        assert bad_code["decision"] == "revise"
        assert bad_code["outcome"] == "deterministic_hygiene"
        assert any("stdlib_in_pip_install:json" in x for x in bad_code["issues"])

        # 3. Deterministic structural hygiene catches semicolon multi-citation stack offline
        bad_stack = pretool.evaluate_reply(
            "Statistical design relies on classic work (Fisher, 1935; Box & Wilson, 1951; Cohen, 1988).",
            prompt="Explain experimental design",
            root=root,
            seal_revisions=False,
        )
        assert bad_stack["decision"] == "revise"
        assert bad_stack["outcome"] == "deterministic_hygiene"

        # 4. run_poq=True enforces PoQGate FORCE_UNCERTAINTY pre-reply
        overclaim = (
            "Definitely proven guaranteed fact: Xenomorphic quantum hyper-crystal lattices always yield "
            "exactly 99.94% superconductivity at room pressure."
        )
        poq_res = pretool.evaluate_reply(
            overclaim,
            prompt="Explain superconductors",
            root=root,
            seal_revisions=False,
            run_poq=True,
        )
        assert poq_res["decision"] == "revise"
        assert poq_res["outcome"] == "poq_force_uncertainty"
    finally:
        shutil.rmtree(root)


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for t in tests:
        print(f"[RUN] {t.__name__}")
        t()
    print(f"PASS: {len(tests)} anti-hallucination gate tests")
