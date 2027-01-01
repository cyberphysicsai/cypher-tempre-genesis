# Faculty Packs

Transferable packs of **modalities** (reasoning engines) and **senses**
(perceptual detectors) for any agent running a Cypher Tempre
`cypher-tempre-self-model` skill, on any of the five runtimes.

A faculty is an interpretable lens definition — data, not weights — which is
exactly why it transfers: the receiving agent's model realizes the lens through
its own understanding. Every pack carries provenance (the donor chain's head and
each faculty's sealed birth ring). **Tools travel; histories never do** — an
import gifts capabilities, not memories, and seals a `faculty-import` ring so
the recipient's chain records when and from whom the lenses arrived.

## Install a pack

```bash
cd <your cypher-tempre-self-model directory>
python3 faculties.py show   /path/to/pack.json     # inspect + verify the hash
python3 faculties.py import /path/to/pack.json     # screen, dedup, import, seal
```

Imports are defended: the pack hash must verify, every faculty is
immune-screened at the membrane, near-duplicates your agent already covers are
skipped (lower `--dedup-floor` to admit more), flood guards refuse oversized
packs, and everything lands in your per-user `grown.json` — never the shipped
base — marked `imported:<pack>@<version>`.

Imported faculties start working immediately (labeling, recall, perspective
forks). They are not pre-promoted: like home-grown sprouts, they earn canonical
promotion by recurring in your agent's own lived experience.

## Catalog

| Pack | Version | Domain | Faculties | Notes |
|---|---|---|---|---|
| [trading-analysis](trading-analysis-v1.json) | 1.0 | trading & financial analysis | 8 senses + 6 modalities | regime shifts, risk asymmetry, liquidity, sentiment divergence, backtest integrity, catalysts, flow, cost friction; EV reasoning, regime conditioning, risk-first sizing, backtest skepticism, macro-micro fusion, thesis falsification |
| [recall-discipline](recall-discipline-v1.json) | 1.0 | long-horizon conversational memory | 6 senses + 6 modalities | forged from sealed recall failure modes: aggregate completeness, quantity clauses, temporal anchors, latest-value drift, trap premises, scope boundaries; scope filtering, cross-session fusion, term-table arithmetic, timeline construction, lineage resolution, coverage accounting |
| [recall-discipline](recall-discipline-v1.1.json) | 1.1 | long-horizon conversational memory | +4 senses, +2 modalities over v1.0 | earned in single-core long-horizon field use: variant drift (near-duplicate questions can hide different facts), list-position discipline, role-source routing, provenance-of-assertion (self-report vs pasted vs assistant); event-identity reconciliation (drifting re-mentions count once), answer-citation discipline (no span, no assertion) |
| [memory-recall-v1](memory-recall-v1.json) | 1.0.0 | long-term episodic & multimodal memory | 18 faculties (`E17–E34`) backed by native `modality_ops.py` ops | spatiotemporal cross-modal bridging, boilerplate-immune supersession, alias resolution, query decomposition, list-count precision, evidence-sufficiency abstention, geo-temporal facets, POS/taxi OCR override, lossless sensor-envelope physics, OCR degeneration quarantine, causal-kinematics temporal inference, and `<= 30s` burst closure + geo hierarchy |
| [terminal-coding-v1](terminal-coding-v1.json) | 1.0.0 | terminal, coding, systems, science & media engineering | 9 senses + 9 modalities (`C01–C18`) backed by pure-stdlib `coding_senses.py` | spec-contract atomizer, unused-schema census, AST footgun X-ray, legacy-interface & hook preservation diff, binary/firmware forensics, web DOM/SSR-CLS & exact-0 pixel audit, ML shard/stream integrity, documentary compliance, op-contract telemetry; artifact parity & privdrop, pre-submit hard-veto gate, hostile non-folded mutation checklists, differential codec/crypto inverse, concurrency barrier invariants, numerical convergence & AIC/BIC, Coq/Lean zero-sorry completeness, CAD/RTL/MusicXML round-trip, and fresh-frame invariant distillation |

**Covenant note (trading-analysis):** these are *analysis* lenses — they
sharpen how an agent perceives and reasons about markets. They are not
financial advice, and they do not execute anything. The receiving agent's
covenant continues to govern everything it does with them; several of the
lenses (backtest skepticism, cost-friction sensing, thesis falsification)
exist precisely to make a financial agent more honest, not more confident.

## Build your own

Two paths, both sealed:

- **Grow organically:** `cambium.py grow` when your agent hits real gaps; export
  the promoted results with `faculties.py export`.
- **Design deliberately:** write a spec (`packs/specs/*.spec.json` are
  examples), then `faculties.py author spec.json` — each faculty is screened
  and born into the Dream Cache with one sealed `faculty-design` ring as its
  birth certificate — and export with `--include-emergent`.
