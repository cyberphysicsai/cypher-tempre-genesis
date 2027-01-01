#!/usr/bin/env python3
"""Tests for Cypher Tempre Genesis v3.39.0 Long-Term Episodic & Multimodal Memory Suite.

Covers:
1. All 18 native stdlib memory operators in modality_ops (OPS & _PRIMITIVE_OPS).
2. Hash-verified packs/memory-recall-v1.json verification, clean import, and native op execution.
3. Hippocampus schema v3: ring_meta, OCR repetition-loop sanitization, zero-API similar_to,
   hierarchical facet_locations, lossless sweep_range, field_grep, <=30s burst_siblings,
   and boilerplate-immune supersession_lineage.
4. Dream.consolidate_memory() materializing entity_directory.json & episode_timeline.txt.
5. PoQGate TRUNCATED_SOURCE_RISK advisory on degenerated OCR evidence (zero impact on clean text).
6. Bundle parity of packs/memory-recall-v1.json and VERSION=3.39.0 across all 5 runtimes.
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SKILL = REPO / "skills" / "claude" / "cypher-tempre-self-model"
BUNDLES = [REPO / "skills" / r / "cypher-tempre-self-model" for r in ("claude", "codex", "hermes", "nanoclaw", "openclaw")]
sys.path.insert(0, str(SKILL))

import dream  # noqa: E402
import faculties  # noqa: E402
import hippocampus  # noqa: E402
import modality_ops as mo  # noqa: E402
import poq  # noqa: E402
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
    print("=== v3.39.0 Memory Architecture Test Suite ===")

    # 1. Native modality_ops memory suite (E17-E34)
    st = mo.spatiotemporal_episode_bridge("What did I order for dinner in Porto on 2025-02-22?")
    check("E17 spatiotemporal bridge detects ISO date & bridge cues",
          st["needs_spatiotemporal_bridge"] and "2025-02-22" in st["iso_dates"])

    sup_bp = mo.chronological_supersession_sense(
        "Your reservation is confirmed for May 10. Free cancellation policy: you can cancel up to 24h before."
    )
    sup_real = mo.chronological_supersession_sense(
        "Subject: Reservation Cancellation Notice\nYour hotel booking has been cancelled and refunded."
    )
    check("E18 boilerplate-immune supersession keeps policy boilerplate CONFIRMED",
          sup_bp["state_tag"] == "CONFIRMED_OR_FINAL", str(sup_bp))
    check("E18 real cancellation detected as CANCELLED_OR_SUPERSEDED",
          sup_real["state_tag"] == "CANCELLED_OR_SUPERSEDED", str(sup_real))

    ent = mo.personal_entity_alias_sense("Did my flatmate book the holiday hotel with code AB12345?")
    check("E19 alias & code extraction",
          "flatmate" in ent["alias_expansions"] and "AB12345" in ent["alphanumeric_codes"])

    dec_list = mo.multihop_query_decomposer("Can you help me recall all the photos I took during meals on my trip?")
    dec_open = mo.multihop_query_decomposer("List all the hotels I stayed at in Glasgow.")
    dec_num = mo.multihop_query_decomposer("How much did I spend on dental care in 2022?")
    check("E20 classifies media-item list_recall vs open entity list vs number",
          dec_list["query_shape"] == "list_recall" and dec_open["query_shape"] == "open_end" and dec_num["query_shape"] == "number",
          f"{dec_list['query_shape']}, {dec_open['query_shape']}, {dec_num['query_shape']}")

    lc = mo.list_count_precision_modality("20250509_232737, 20250509_232753, 20250509_232802", "20250509_232737 20250509_232753")
    check("E21 detects ungrounded IDs and <=120s bursts",
          lc["ungrounded_ids"] == ["20250509_232802"] and len(lc["burst_photo_clusters"]) == 2, str(lc))

    ab = mo.evidence_sufficiency_abstention_sense("20250509_999999", "20250509_232737")
    check("E22 flags hallucinated memory ID", not ab["evidence_grounded"] and "20250509_999999" in ab["ungrounded_ids"])

    pos = mo.pos_receipt_taxi_ocr_disambiguation("ABANCA\nRADIO TAXI\nLICENCIA 23\nORIGEN: Calle A\nIMPORTE: 10,35 EUR")
    check("E30 POS/taxi OCR extracts European comma decimal and overrides VLM caption",
          pos["taxi_receipt_detected"] and pos["override_vlm_caption"] and "10.35" in pos["parsed_ocr_amounts"], str(pos))

    phys = mo.sensor_envelope_media_physics_sense(
        "Which slow-motion videos did I take?", "duration=20.0s file_size=40000000 width=1920 height=1080"
    )
    check("E31 sensor-envelope computes bitrate & recognizes physics query",
          phys["asks_media_physics"] and phys["bitrate_mbps"] == 16.0 and not phys["missing_sensor_telemetry_warning"], str(phys))

    spam = "Hotel Receipt\nDate: 2025-02-28\n" + ("Ajustes | Saldo | 7.00 | 7.35\n" * 25)
    deg = mo.summary_degeneration_quarantine_sense("", spam)
    clean_txt, was_deg = mo.sanitize_ring_text(spam)
    check("E32 detects OCR repetition loop and sanitizes spam",
          deg["degeneration_detected"] and was_deg and len(clean_txt) < len(spam) // 2, str(deg))

    kin = mo.causal_kinematics_temporal_inference(
        "How long did I wait in the taxi queue after landing?",
        "Boarding pass departed 20:25 BST; arrivals photo 00:16 CET; taxi 00:31 CET"
    )
    check("E33 flags first-photo-is-not-arrival kinematics risk",
          kin["first_photo_not_arrival_risk"] and "BST" in kin["timezone_markers_found"], str(kin))

    bc = mo.burst_closure_geo_hierarchy_modality(
        "20250509_232737 20250509_232753 20250509_232802",
        "Domaine de Capelongue, Bonnieux, Apt, Vaucluse, Provence-Alpes-Cote d'Azur, France"
    )
    check("E34 detects <=30s burst cluster and preserves full admin_chain including Apt",
          len(bc["tight_30s_burst_clusters"]) == 1 and "Apt" in bc["geo_hierarchy_samples"][0]["admin_chain"], str(bc))

    # 2. Pack verification, clean import, and native op execution
    pack_path = SKILL / "packs" / "memory-recall-v1.json"
    pack = json.loads(pack_path.read_text(encoding="utf-8"))
    check("memory-recall-v1.json has 18 faculties and valid pack_sha256",
          len(pack["faculties"]) == 18 and faculties.pack_hash(pack) == pack["pack_sha256"])

    with tempfile.TemporaryDirectory() as tmp:
        import shutil
        root = Path(tmp)
        shutil.copytree(SKILL / "registry", root / "registry")
        tc = tcmod.Timechain(root)
        tc.genesis(name="MemoryTestAgent", covenant=["love"])
        res = faculties.import_pack(root, pack)
        check("faculties.import_pack cleanly imports all 18 memory faculties (0 errors)",
              len(res["imported"]) == 18 and not res.get("errors"),
              f"imported={len(res['imported'])} skipped={len(res.get('skipped', []))} errors={res.get('errors')}")
        for f in pack["faculties"]:
            out = mo.run_for(f["name"], "Test memory query 2025-02-22 20250222_120000", "sample context")
            check(f"native op executes for '{f['name'][:42]}'", isinstance(out, dict))

        # 3. Hippocampus schema v3 end-to-end
        tc.seal("memory", {
            "item_id": "20250222_120000", "modality": "image", "timestamp": "2025-02-22 12:00:00",
            "location_name": "Domaine, Bonnieux, Apt, Vaucluse, France",
            "caption": "Fluffy white cat peeking behind curtain at breakfast table",
            "entities": ["Grace", "Bonnieux"],
            "labels": {"embedding": [1.0, 0.0, 0.0, 0.0], "entities": ["Grace"]},
            "sensor_meta": {"width": 4032, "height": 3024, "focal_length": 26},
        })
        tc.seal("memory", {
            "item_id": "20250222_120018", "modality": "image", "timestamp": "2025-02-22 12:00:18",
            "location_name": "Domaine, Bonnieux, Apt, Vaucluse, France",
            "caption": "White feline resting quietly near the same window",
            "entities": ["Grace"],
            "labels": {"embedding": [0.98, 0.2, 0.0, 0.0], "entities": ["Grace"]},
        })
        tc.seal("memory", {
            "item_id": "email_hotel_1", "modality": "email", "timestamp": "2025-02-20 10:00:00",
            "summary": "Your reservation at Hotel Alpha is confirmed. Free cancellation policy applies.",
            "entities": ["Hotel Alpha"],
            "labels": {"embedding": [0.0, 1.0, 0.0, 0.0], "entities": ["Hotel Alpha"]},
        })
        tc.seal("memory", {
            "item_id": "email_hotel_2", "modality": "email", "timestamp": "2025-02-21 15:00:00",
            "summary": "Subject: Reservation Cancellation Notice. Your booking at Hotel Alpha has been cancelled.",
            "entities": ["Hotel Alpha"],
            "labels": {"embedding": [0.0, 0.99, 0.1, 0.0], "entities": ["Hotel Alpha"]},
        })
        tc.seal("memory", {
            "item_id": "receipt_loop", "modality": "image", "timestamp": "2025-02-28 20:00:00",
            "location_name": "Porto, Portugal",
            "ocr_text": spam,
            "labels": {"embedding": [0.0, 0.0, 1.0, 0.0]},
        })

        hip = hippocampus.Hippocampus(root)
        b_res = hip.build()
        check("Hippocampus schema v3 builds cleanly", b_res["indexed"] >= 6 and hip._meta.get("schema") == 3, str(hip._meta))

        # Find ring indices for the 5 memory rings
        swept = hip.sweep_range(start="2025-02-20", end="2025-02-28")
        check("Hippocampus lossless sweep_range returns all 5 memory rings with badges",
              len(swept) == 5 and any(r["degenerated"] for r in swept) and any(r["has_sensor"] for r in swept),
              str(swept))

        cat_r1 = next(r["ring_idx"] for r in swept if r["item_id"] == "20250222_120000")
        cat_r2 = next(r["ring_idx"] for r in swept if r["item_id"] == "20250222_120018")
        sim = hip.similar_to([cat_r1], limit=3, mode="max")
        check("Hippocampus E28 zero-API similar_to ranks paraphrased sibling #2",
              len(sim) >= 2 and sim[0][0] == cat_r1 and sim[1][0] == cat_r2, str(sim))

        facs = hip.facet_locations()
        check("Hippocampus E25/E34 facet_locations groups France & Portugal and preserves Apt",
              "France" in facs["countries"] and "Portugal" in facs["countries"] and "Apt" in facs["countries"]["France"]["top_places"],
              str(facs))

        fg = hip.field_grep("Porto", fields=["caption", "ocr_text", "summary"])
        check("Hippocampus E29 field_grep excludes location_name noise", len(fg) == 0, str(fg))
        fg_cat = hip.field_grep("peeking", fields=["caption"])
        check("Hippocampus E29 field_grep finds caption match", len(fg_cat) == 1 and fg_cat[0]["ring_idx"] == cat_r1, str(fg_cat))

        bs = hip.burst_siblings([cat_r1], window_sec=60)
        check("Hippocampus E29/E34 burst_siblings finds <=30s sibling",
              len(bs) == 2 and any(r["ring_idx"] == cat_r2 and r["tight_30s_burst"] for r in bs), str(bs))

        lin = hip.supersession_lineage("Hotel Alpha")
        states = [r["state_tag"] for r in lin]
        check("Hippocampus E18 supersession_lineage orders CONFIRMED -> CANCELLED",
              "CONFIRMED_OR_FINAL" in states and "CANCELLED_OR_SUPERSEDED" in states
              and states.index("CONFIRMED_OR_FINAL") < states.index("CANCELLED_OR_SUPERSEDED"),
              str(lin))

        # 4. Dream.consolidate_memory()
        cons = dream.Dream(root, registry_root=root).consolidate_memory()
        ent_json = json.loads(Path(cons["entity_directory"]).read_text(encoding="utf-8"))
        tl_txt = Path(cons["episode_timeline"]).read_text(encoding="utf-8")
        check("Dream.consolidate_memory creates entity_directory.json & episode_timeline.txt",
              cons["entities_indexed"] >= 2 and any(e["name"] == "Grace" for e in ent_json["entities"]) and "2025-02-22" in tl_txt,
              str(cons))

        # 5. PoQ TRUNCATED_SOURCE_RISK check
        gate = poq.PoQGate(poq.policy_thresholds(root))
        chain_rings = tc.load()
        v_bad = gate.evaluate("The hotel total was 445.26 EUR.", chain_rings, evidence_texts=[spam])
        v_ok = gate.evaluate("The cat sat by the window.", chain_rings, evidence_texts=["A white cat sat by the window."])
        check("PoQ flags TRUNCATED_SOURCE_RISK on degenerated OCR evidence",
              v_bad.get("truncated_source_risk") is True, str(v_bad))
        check("PoQ stays clean (no truncated_source_risk) on normal evidence",
              not v_ok.get("truncated_source_risk"), str(v_ok))

    # 6. Bundle parity across all 5 runtimes
    ref_pack = pack_path.read_bytes()
    ref_ver = (SKILL / "VERSION").read_text(encoding="utf-8").strip()
    ver_tuple = tuple(int(x) for x in ref_ver.split(".")[:3])
    check("VERSION >= 3.39.0 and identical across all 5 bundles",
          ver_tuple >= (3, 39, 0) and all((b / "VERSION").read_text(encoding="utf-8").strip() == ref_ver for b in BUNDLES),
          f"ref_ver={ref_ver}")
    check("packs/memory-recall-v1.json identical across all 5 bundles",
          all((b / "packs" / "memory-recall-v1.json").exists() and (b / "packs" / "memory-recall-v1.json").read_bytes() == ref_pack for b in BUNDLES))

    print(f"\n=== RESULT: {PASS} passed, {FAIL} failed ===")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
