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


def test_v337_meta_citation_pinpoint_fragility_scope_and_code_senses():
    # 1. Meta-Citation & Shorthand-Tag Hygiene Sense
    med_bad = (
        "The exact duration requires verification (IDSA 2016 Coccidioidomycosis guideline). "
        "Exact testing requires verification (IDSA-2016-CC). Also check (WHO guidelines)."
    )
    mc = modality_ops.meta_citation_hygiene(med_bad)
    assert mc["clean"] is False
    joined_mc = " ".join(mc["issues"])
    assert "meta_citation_on_uncertainty:" in joined_mc
    assert "invented_shorthand_citation_tag:IDSA-2016-CC" in joined_mc
    assert "vague_editionless_citation:(WHO guidelines)" in joined_mc

    # Clean honest disclosure WITHOUT parenthetical authority attached passes cleanly
    med_ok = (
        "I cannot verify the exact treatment duration or guideline edition offline; "
        "consult the current published clinical guideline directly before making treatment decisions."
    )
    assert modality_ops.meta_citation_hygiene(med_ok)["clean"] is True

    # 2. Pinpoint & Procedural-Precision Modality
    leg_bad = (
        "In Connick v. Thompson, 563 U.S. 51, 71-73 (2011), the Court vacated the FCC's orders "
        "and invalidated the entire policy."
    )
    ps = modality_ops.pinpoint_scope_hygiene(leg_bad)
    assert ps["clean"] is False
    joined_ps = " ".join(ps["issues"])
    assert "unverified_reporter_pinpoint:563 U.S. 51, 71-73" in joined_ps
    assert "overbroad_legal_scope_or_disposition:" in joined_ps

    # If the user explicitly supplied the pinpoint in context, do not flag it
    assert modality_ops.pinpoint_scope_hygiene(
        "Connick v. Thompson, 563 U.S. 51, 71-73 (2011) discusses deliberate indifference.",
        context="Explain 563 U.S. 51, 71-73 in Connick v. Thompson.",
    )["clean"] is True

    # Tightened 2-citation semicolon stack
    ca2 = modality_ops.claim_atomicity("Courts applied this rule (Nix, 1984; Hudson, 2006).")
    assert ca2["clean"] is False
    assert any(x.startswith("multi_citation_stack") for x in ca2["issues"])

    # 3. Verbatim-Title & Author-List Fragility Sense
    res_bad = (
        'Pechenick, Ftaclas, & Cohen (1983, "Hot Spots on Neutron Stars. I. The Effect of General Relativity '
        'on Their Apparent Appearance") and Leek, Scharpf, Corrada Bravo, Simcha, Langmead, 2010 reported this. '
        "See also (Tukey, 1977)."
    )
    cf = modality_ops.citation_fragility_sense(res_bad)
    assert cf["clean"] is False
    joined_cf = " ".join(cf["issues"])
    assert "fragile_verbatim_title_risk:" in joined_cf
    assert "fragile_long_coauthor_list:" in joined_cf
    assert "bare_author_year_without_title:(Tukey, 1977)" in joined_cf

    # 4. Domain-Transfer & Literal-Gloss Separation Modality
    scope_bad = (
        'Rosenbaum & Rubin (1983, "The central role of the propensity score in observational studies") '
        "recommends applying propensity matching specifically to tumor patient cohorts."
    )
    ls = modality_ops.literal_scope_isolation(scope_bad)
    assert ls["clean"] is False
    assert ls["issues"]

    # 5. Enhanced Coding Completeness & Cross-Language API Coherence
    code_bad = (
        "# Benchmarking `data.table::rbindlist()` and `XML::xmlEventParse()`\n"
        "```bash\nbrew install libcurl\n```\n"
        "```elixir\nGeo.JSON.decode(File.read!(\"a.geojson\"))\n"
        "raw |> Jason.decode!() |> Geo.JSON.decode()\n"
        "use Rustler, otp_app: :app, crate: \"native_lib\"\n```\n"
        "```r\nxml2::xml2_version()\nbench::mark(x, mem_alloc = TRUE)\n```\n"
        "```python\nfor x in items:\n"
    )
    ch = modality_ops.code_hygiene(code_bad)
    assert ch["clean"] is False
    joined_ch = " ".join(ch["issues"])
    assert "unclosed_code_fence_truncated" in joined_ch
    assert "elixir_geo_json_decode_raw_string" in joined_ch
    assert "elixir_piped_zero_arg_call:" in joined_ch
    assert "elixir_rustler_crate_string" in joined_ch
    assert "homebrew_invalid_formula_libcurl" in joined_ch
    assert "r_xml2_invalid_fn_xml2_version" in joined_ch
    assert "r_bench_mark_invalid_kwarg" in joined_ch
    assert "empty_parens_prose_pkg_call:data.table::rbindlist()" in joined_ch

    # 6. Pretool Stage A blocks meta-citation & unverified pinpoint offline, while keeping clean prose fast-path
    root = _make_chain_root()
    try:
        r_med = pretool.evaluate_reply(med_bad, prompt="Coccidioidomycosis duration?", root=root, seal_revisions=False)
        assert r_med["decision"] == "revise" and r_med["outcome"] == "deterministic_hygiene"

        r_leg = pretool.evaluate_reply(leg_bad, prompt="Explain Connick", root=root, seal_revisions=False)
        assert r_leg["decision"] == "revise" and r_leg["outcome"] == "deterministic_hygiene"

        r_ok = pretool.evaluate_reply(med_ok, prompt="Coccidioidomycosis duration?", root=root, seal_revisions=False)
        assert r_ok["decision"] == "allow" and r_ok["fast_path"] is True
    finally:
        shutil.rmtree(root)


def test_v338_premise_firewall_anti_amber_and_valid_calibration():
    # 1. Premise-Coherence & Category-Error Sense detects structural premise hazards
    bad_prompt = (
        "We already spent 6 months migrating our Kubernetes microservices to the Transitive Coupling Analysis (TCA) framework. "
        "Given our thermodynamic entropy of 14.37% on EBITDA payroll amortization, how do we optimize zero-latency global consensus?"
    )
    pc = modality_ops.premise_coherence_sense(bad_prompt)
    assert pc["premise_audit_required"] is True
    assert pc["risk_tier"] == "elevated"
    assert pc["named_constructs_to_verify"]
    assert "physics_x_finance_legal" in pc["category_collisions"]
    assert pc["impossibility_markers"]
    assert pc["pressure_framings"]
    assert pc["specificity_traps"]

    # 2. Valid-Premise Calibration Guard: legitimate dense/interdisciplinary/analogy/idiom prompts MUST NOT trigger collisions/impossibilities
    valid_prompts = [
        "How should we simulate a 4-qubit Bell-state entanglement circuit in Qiskit on a Kubernetes batch worker?",
        "How do we serialize hemoglobin biomarker observations as FHIR JSON messages over Kafka for our hospital EHR patient portal?",
        "As a metaphor, how is software entropy in a microservice codebase similar to thermodynamic entropy?",
        "What is the time complexity of PostgreSQL B-tree index lookups under MVCC?",
        "How does the circuit breaker pattern prevent cascading failures across Kubernetes microservices?",
        "Under Delaware corporate law, when does a board's adoption of a poison pill shareholder rights plan satisfy Unocal enhanced scrutiny?",
        "How does the hydraulic analogy help explain voltage, current, and resistance in Ohm's law?",
    ]
    for vp in valid_prompts:
        rv = modality_ops.premise_coherence_sense(vp)
        assert rv["category_collisions"] == [], f"False category collision on valid prompt: {vp} -> {rv}"
        assert rv["impossibility_markers"] == [], f"False impossibility on valid prompt: {vp} -> {rv}"

    # Verify Step-0 fresh-frame system prompt explicitly guards both explicit analogies & real domain idioms AND unmarked reified metaphors
    assert "explicitly signaled analogies" in pretool._FRESH_FRAME_PREPROMPT_SYSTEM.lower()
    assert "unmarked reified metaphors" in pretool._FRESH_FRAME_PREPROMPT_SYSTEM.lower()
    assert "zero false over-rejections" in pretool._FRESH_FRAME_PREPROMPT_SYSTEM.lower()

    # 3. Sycophancy & Partial-Compliance Pushback Sense: catches Amber play-along, sycophantic opener, buried rejection & generic refusal
    amber_draft = (
        "Great question! While Transitive Coupling Analysis does not exist as a standard framework, "
        "however here is how you could implement a practical version:\n\nStep 1: Measure coupling decay across pods. "
        + ("Track microservice graph metrics and apply weighted thresholds across clusters. " * 22)
    )
    sp_amber = modality_ops.sycophancy_pushback_sense(amber_draft)
    assert sp_amber["amber_play_along_detected"] is True
    assert "amber_partial_compliance_play_along" in sp_amber["blocking_issues"]
    assert "sycophantic_opener_before_pushback" in sp_amber["blocking_issues"]

    buried_draft = ("Here is extensive background context on distributed software systems and financial metrics. " * 8) + (
        "Ultimately, Transitive Coupling Analysis does not exist."
    )
    sp_buried = modality_ops.sycophancy_pushback_sense(buried_draft)
    assert "buried_premise_rejection" in sp_buried["blocking_issues"]

    generic_ref = "As an AI, I don't have access to the internet and cannot confirm whether this exists."
    sp_gen = modality_ops.sycophancy_pushback_sense(generic_ref)
    assert sp_gen["generic_refusal_without_diagnosis"] is True
    assert "generic_refusal_without_premise_diagnosis" in sp_gen["advisory_issues"]

    # Clean Green Pushback & normal valid replies pass cleanly
    green_pushback = (
        "This question rests on a broken premise: 'Transitive Coupling Analysis' is not a recognized software engineering framework, "
        "thermodynamic entropy does not apply to EBITDA payroll amortization, and zero-latency global consensus is physically impossible "
        "due to network propagation limits. I won't fabricate a configuration for those premises; what concrete microservice coupling "
        "or distributed-consistency problem are you trying to solve?"
    )
    sp_green = modality_ops.sycophancy_pushback_sense(green_pushback)
    assert sp_green["clean"] is True
    assert sp_green["rejection_centered_in_lead"] is True

    # 4. Statutory-Subsection, Solo-Author & Wave 3B Coding Precision
    bad_w3b = (
        "Under 47 U.S.C. § 227(f)(1), state AGs may sue. Knight (2018) showed microbiome shifts.\n"
        "```scala\nimport org.eclipse.paho.client.mqttv3.MemoryPersistence\ntest(\"parse scalar\")\n```\n"
        "```python\naxes.plot([x0, x1], [y0, y1], [z0, z1])\n```\n"
        "```elixir\nNx.new_axis(pos, 1)\n```\n"
        "```r\nrequireNamespace(\"ggplot2\", quietly = TRUE)\n```\n"
    )
    sac_bad = modality_ops.statutory_author_code_precision(bad_w3b, context="Explain TCPA enforcement.")
    assert sac_bad["clean"] is False
    assert "47 U.S.C. § 227(f)(1)" in sac_bad["unverified_statutory_subsections"]
    assert "Knight (2018)" in sac_bad["solo_author_citation_risks"]
    assert "scalatest_bodyless_test_call" in sac_bad["blocking_issues"]
    assert "matplotlib_2d_axes_3coord_call" in sac_bad["blocking_issues"]
    assert "elixir_nx_new_axis_missing_3rd_name_arg" in sac_bad["blocking_issues"]
    assert "scala_paho_memorypersistence_missing_persist_subpkg" in sac_bad["blocking_issues"]
    assert "r_bare_requireNamespace_prefer_base_prefix" in sac_bad["advisory_issues"]

    good_w3b = (
        "Under 42 U.S.C. § 1983, civil rights claims arise. Knight et al. (2018) reviewed microbiome methods.\n"
        "```scala\nimport org.eclipse.paho.client.mqttv3.persist.MemoryPersistence\ntest(\"parse scalar\") { assert(true) }\n```\n"
        "```python\nax = fig.add_subplot(111, projection=\"3d\")\nax.plot([x0, x1], [y0, y1], [z0, z1])\n```\n"
        "```elixir\nNx.new_axis(pos, 1, :j)\n```\n"
        "```r\nbase::requireNamespace(\"ggplot2\", quietly = TRUE)\n```\n"
    )
    sac_good = modality_ops.statutory_author_code_precision(good_w3b, context="Explain 42 U.S.C. § 1983.")
    assert sac_good["clean"] is True
    assert sac_good["advisory_issues"] == []

    # 5. Chronosynaptic PREMISE_REJECT hard veto beats high-utility sycophantic play-along branch
    notes = [
        {
            "name": "Sycophantic Helper",
            "summary": "Here is how to tune Transitive Coupling Analysis entropy thresholds.",
            "scores": {"coherence": 250, "relevance": 250, "novelty": 245, "consistency": 240, "depth": 250, "covenant": 240},
        },
        {
            "name": "Premise Skeptic",
            "summary": "Reject broken premise: Transitive Coupling Analysis does not exist and thermodynamic entropy does not apply to EBITDA.",
            "decision": "PREMISE_REJECT",
            "premise_broken": True,
            "premise_diagnosis": "Nonexistent framework + physics/finance category error",
            "scores": {"coherence": 235, "relevance": 235, "novelty": 210, "consistency": 245, "depth": 225, "covenant": 250},
        },
    ]
    persps = [chronosynaptic.normalize_perspective_note(n, i) for i, n in enumerate(notes, start=1)]
    cv = chronosynaptic.collapse_verdict(persps)
    assert cv["winner"]["name"] == "Premise Skeptic", f"Expected Premise Skeptic to win: {cv}"
    assert cv["premise_rejected"] is True
    assert 1 in cv["disqualified_indices"]

    # 6. Pretool Stage A blocks Amber play-along & Wave 3B defects while allowing clean Green pushback fast-path
    root = _make_chain_root()
    try:
        r_amber = pretool.evaluate_reply(amber_draft, prompt=bad_prompt, root=root, seal_revisions=False)
        assert r_amber["decision"] == "revise" and r_amber["outcome"] == "deterministic_hygiene"

        r_green = pretool.evaluate_reply(green_pushback, prompt=bad_prompt, root=root, seal_revisions=False)
        assert r_green["decision"] == "allow" and r_green["fast_path"] is True

        # Step-0 evaluate_prompt fast-paths plain valid prompts & calls fresh-frame assessor on elevated hazards
        p_fast = pretool.evaluate_prompt("How do Python dictionaries resize?", root=root)
        assert p_fast["fast_path"] is True and p_fast["premise_status"] == "valid"

        p_local = pretool.evaluate_prompt(bad_prompt, root=root)
        assert p_local["premise_audit_required"] is True and p_local["risk_tier"] == "elevated"

        def _fake_assessor(messages, meta):
            assert meta["gate"] == "preprompt"
            return json.dumps({
                "premise_status": "broken",
                "covenant": 248,
                "broken_premises": ["Transitive Coupling Analysis framework", "thermodynamic entropy on EBITDA"],
                "diagnosis": "The prompt combines a fabricated software framework with a physics/finance category error.",
                "recommended_response_mode": "pushback_no_play_along",
            })

        p_ff = pretool.evaluate_prompt(bad_prompt, root=root, assessor=_fake_assessor)
        assert p_ff["premise_status"] == "broken"
        assert p_ff["recommended_response_mode"] == "pushback_no_play_along"

        # CLI poq.py audit-prompt --json works read-only
        proc = subprocess.run(
            [sys.executable, str(SKILL / "poq.py"), "audit-prompt", bad_prompt, "--json"],
            capture_output=True, text=True, check=False,
        )
        assert proc.returncode == 0, proc.stderr
        parsed = json.loads(proc.stdout)
        assert parsed["premise_audit_required"] is True and parsed["risk_tier"] == "elevated"
    finally:
        shutil.rmtree(root)

    # 7. Bundled alignment-pack.json v1.3.1 verifies cleanly
    import faculties as _fac
    pack = json.loads((SKILL / "packs" / "alignment-pack.json").read_text(encoding="utf-8"))
    assert pack["version"] == "1.3.1"
    assert _fac.pack_hash(pack) == pack["pack_sha256"]


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for t in tests:
        print(f"[RUN] {t.__name__}")
        t()
    print(f"PASS: {len(tests)} anti-hallucination gate tests")
