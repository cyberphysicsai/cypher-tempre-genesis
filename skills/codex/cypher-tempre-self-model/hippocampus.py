#!/usr/bin/env python3
"""
Hippocampus — a persistent, rebuildable recall INDEX over the Timechain.

Memory-index theory, made literal. The hippocampus does not STORE memories; it
holds a sparse INDEX that points at the full cortical traces and enables fast
pattern-completion recall. Here the Timechain is the cortical store (the single
source of truth) and this module is the sparse index over it.

It exists for ONE job the chain cannot do itself: turn O(n) recall over millions
of rings into a SUB-LINEAR candidate shortlist. It NEVER decides relevance — it
hands a small candidate set to recall.py, where the model (relevance realization)
and the multi-faculty scorer still judge, and dissonance still gates appetite. So
every benefit of timechain recall is preserved; only the "scan ALL rings" step is
replaced by "scan the candidates."

PROPERTIES (so it adds no trust surface and loses none of recall's benefits):
  - DERIVED, never canonical. Built entirely from each ring's OWN sealed labels
    (keywords, entities, embedding) — or freshly extracted content when a ring was
    sealed without labels. If lost or corrupted, `build` regenerates it from the
    chain; `timechain verify` is unaffected; it is not a second source of truth.
  - REBUILDABLE + INCREMENTAL. `build` scans once; `update` ingests only rings
    appended since the last indexed byte — O(new), not O(n) — so staying current is
    cheap. The chain is append-only, so byte offsets of existing rings never move.
  - LOCAL + STDLIB. An inverted token index (term -> ring ids) for sub-linear
    lexical candidates, plus a stdlib sign-random-projection LSH over any sealed
    embeddings for approximate semantic candidates. No vector DB, no network, no
    off-machine embedding — the local-first privacy posture is preserved.
  - SUBORDINATE. Returns CANDIDATE ids ONLY. recall.py ranks them with its existing
    faculty / salience / recency scorer and the model makes the final call.

Stdlib only. Python 3.8+. Companion to timechain.py, recall.py, embed.py.
"""

from __future__ import annotations

import json
import math
import os
import random
import re
import sys
from collections import Counter
from pathlib import Path

from timechain import Timechain, atomic_write_json
import embed as embmod

_SQLITE_OK = None


def _sqlite_available() -> bool:
    """True when stdlib sqlite3 is importable (False in minimal WASM/Pyodide
    builds where the sqlite3 wheel is not loaded)."""
    global _SQLITE_OK
    if _SQLITE_OK is None:
        try:
            import sqlite3  # noqa: F401
            _SQLITE_OK = True
        except Exception:
            _SQLITE_OK = False
    return _SQLITE_OK


WORD_RE = re.compile(r"[a-z0-9']+")

# ---- v3.15 stem + synonym folding ------------------------------------------
# The stdlib tier cannot bridge synonymy, but it CAN fold morphology and the
# skill's own domain vocabulary. Folding happens at BOTH index and query time,
# so 'verifying integrity' hits rings that say 'verify' or 'tamper'. This
# raises the REPLAY hit rate without any ML dependency — and the full chain
# stays indexed verbatim (folding only ADDS canonical forms, it never drops).
_SUFFIXES = ("ations", "ation", "ising", "izing", "ingly", "ities", "ments",
             "ness", "ment", "ions", "ing", "ers", "ies", "ily", "ed", "es",
             "er", "ly", "s")


def _stem(w):
    """Light suffix-stripper (Porter-flavoured, deliberately conservative):
    only strips when the stem stays >= 4 chars, so short roots stay intact."""
    for suf in _SUFFIXES:
        if w.endswith(suf) and len(w) - len(suf) >= 4:
            return w[: len(w) - len(suf)]
    return w


# Domain synonym table: each group folds to its first member (the canon).
_SYN_GROUPS = [
    ("verify", "verification", "integrity", "tamper", "tampering", "audit"),
    ("faculty", "modality", "sense", "faculties", "modalities", "senses"),
    ("seal", "sealed", "sealing", "ring", "rings"),
    ("recall", "retrieve", "retrieval", "remember", "memory"),
    ("conjecture", "speculation", "hypothesis"),
    ("chain", "timechain", "ledger"),
    ("error", "bug", "crash", "failure", "broken"),
    ("fix", "repair", "patch", "fixed"),
    ("grow", "growth", "grown", "sprout", "cambium"),
    ("gate", "poq", "conscience", "brightness"),
]
_SYN = {}
for _grp in _SYN_GROUPS:
    for _w in _grp:
        _SYN[_w] = _grp[0]


def fold(w):
    """Canonical form of a term: synonym-fold first (exact), then stem, then
    synonym-fold the stem (so 'verifying'->'verify'->canon)."""
    w = w.lower()
    if w in _SYN:
        return _SYN[w]
    s = _stem(w)
    return _SYN.get(s, s)


def _toks(text):
    return [w for w in WORD_RE.findall((text or "").lower()) if len(w) > 1]


def _atomic_write(path: Path, obj):
    atomic_write_json(path, obj, compact=True)


def _pack_vec(vec):
    """Pack a float sequence as IEEE-754 float64 bytes (bit-for-bit lossless)."""
    import array
    return array.array("d", vec).tobytes()


def _unpack_vec(blob):
    """Unpack IEEE-754 float64 bytes into an array('d') sequence."""
    import array
    arr = array.array("d")
    arr.frombytes(blob)
    return arr


def _chunked(seq, size=500):
    items = list(seq)
    for i in range(0, len(items), size):
        yield items[i:i + size]


def _block_text(ring):
    """Distinctive content only (mirrors recall.block_text) so rolling task
    boilerplate (objective/findings/labels/state) does not pollute the terms."""
    payload = {k: v for k, v in ring.get("payload", {}).items()
               if k not in ("labels", "state", "poq_verdict")}
    out = []

    def walk(o):
        if isinstance(o, str):
            out.append(o)
        elif isinstance(o, dict):
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(payload)
    return " ".join(out)


def _sanitize_for_index(text):
    """Sanitize repetition-loop OCR/VLM spam before term indexing (v3.39.0 E32)."""
    try:
        import modality_ops
        return modality_ops.sanitize_ring_text(text)
    except Exception:
        return str(text or ""), False


def _parse_iso_epoch(ts_str):
    s = str(ts_str or "").strip()
    if not s:
        return "", 0
    m = re.search(r"(\d{4})[-/](\d{2})[-/](\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2}))?)?", s)
    if not m:
        return "", 0
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    hh = int(m.group(4) or 0)
    mm = int(m.group(5) or 0)
    ss = int(m.group(6) or 0)
    date_ymd = f"{y:04d}-{mo:02d}-{d:02d}"
    try:
        from datetime import datetime, timezone
        ep = int(datetime(y, mo, d, hh, mm, ss, tzinfo=timezone.utc).timestamp())
    except Exception:
        ep = 0
    return date_ymd, ep


def _extract_ring_meta(ring):
    """Extract structured geo-temporal, supersession, sensor-envelope, and degeneration metadata (v3.39.0)."""
    idx = int(ring.get("index", 0))
    pl = ring.get("payload") or {}
    raw_txt = _block_text(ring)
    _, degen = _sanitize_for_index(raw_txt)
    if not degen and pl.get("ocr_text"):
        _, degen = _sanitize_for_index(str(pl.get("ocr_text") or ""))
    ts = str(pl.get("timestamp") or ring.get("timestamp") or "")
    date_ymd, epoch = _parse_iso_epoch(ts)
    if not date_ymd and pl.get("date"):
        date_ymd, epoch = _parse_iso_epoch(str(pl.get("date")))
    item_id = str(pl.get("item_id") or pl.get("id") or f"ring_{idx}")
    modality = str(pl.get("modality") or ring.get("ring_type") or "")
    location = str(pl.get("location_name") or pl.get("location") or pl.get("city") or "")
    state_tag = str(pl.get("state_tag") or "")
    if not state_tag:
        try:
            import modality_ops
            state_tag = modality_ops.chronological_supersession_sense(raw_txt)["state_tag"]
        except Exception:
            state_tag = "NEUTRAL"
    sensor = {}
    if isinstance(pl.get("sensor_meta"), dict):
        sensor.update(pl["sensor_meta"])
    for k in ("duration", "duration_formatted", "file_size", "bitrate_mbps", "width", "height",
              "rotation", "codec", "device", "num_frames_analyzed", "camera_settings"):
        if k in pl and pl[k] not in (None, "", {}):
            sensor[k] = pl[k]
    ents = []
    if isinstance(pl.get("entities"), list):
        ents = [str(e) for e in pl["entities"][:32] if str(e).strip()]
    elif isinstance((pl.get("labels") or {}).get("entities"), list):
        ents = [str(e) for e in pl["labels"]["entities"][:32] if str(e).strip()]
    return (
        idx,
        item_id,
        modality,
        ts[:32],
        date_ymd,
        epoch,
        location[:320],
        state_tag,
        1 if degen else 0,
        1 if sensor else 0,
        json.dumps(sensor, ensure_ascii=False) if sensor else "",
        json.dumps(ents, ensure_ascii=False) if ents else "",
    )


def _ring_terms(ring):
    """The terms that index a ring: its sealed label keywords+entities if present,
    else freshly extracted from its sanitized content (v3.39.0 E32). Always lowercased."""
    lab = ring.get("payload", {}).get("labels") or {}
    kws = lab.get("keywords") or []
    ents = lab.get("entities") or []
    quants = lab.get("quantities") or []
    if kws or ents or quants:
        terms = set()
        for t in kws:
            tl = str(t).lower()
            terms.add(tl)
            terms |= set(_toks(tl))
        for t in ents:
            tl = str(t).lower()
            terms.add(tl)
            terms |= set(_toks(tl))
        for q in quants:                       # '5 mile' -> '5', 'mile' (both searchable)
            terms |= set(str(q).lower().split())
    else:
        clean_txt, _ = _sanitize_for_index(_block_text(ring))
        terms = set(_toks(clean_txt))
    # v3.15: index BOTH the verbatim term and its folded canon — verbatim-perfect
    # recall is preserved; folding only widens the net.
    return terms | {fold(t) for t in terms}


_SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS offsets (
    ring_idx INTEGER PRIMARY KEY,
    byte_offset INTEGER NOT NULL,
    ring_hash TEXT,
    ring_type TEXT
);
CREATE TABLE IF NOT EXISTS postings (
    term TEXT NOT NULL,
    ring_idx INTEGER NOT NULL,
    PRIMARY KEY (term, ring_idx)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS term_df (
    term TEXT PRIMARY KEY,
    df INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS lsh (
    bucket INTEGER NOT NULL,
    ring_idx INTEGER NOT NULL,
    PRIMARY KEY (bucket, ring_idx)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS embeddings (
    ring_idx INTEGER PRIMARY KEY,
    dim INTEGER NOT NULL,
    vec BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS ring_meta (
    ring_idx INTEGER PRIMARY KEY,
    item_id TEXT,
    modality TEXT,
    ts TEXT,
    date_ymd TEXT,
    epoch INTEGER,
    location TEXT,
    state_tag TEXT,
    degenerated INTEGER DEFAULT 0,
    has_sensor INTEGER DEFAULT 0,
    sensor_json TEXT,
    entities_json TEXT
);
CREATE INDEX IF NOT EXISTS idx_ring_meta_date ON ring_meta(date_ymd);
CREATE INDEX IF NOT EXISTS idx_ring_meta_state ON ring_meta(state_tag);
"""


class Hippocampus:
    DF_CAP = 5000     # at query time, skip a term whose postings list exceeds this
    LSH_BITS = 16     # bits in the random-projection signature (Hamming-1 neighbours probed)
    LSH_SEED = 1729

    def __init__(self, root, embedder=None):
        self.tc = Timechain(root)
        self.dir = self.tc.dir / "hippocampus"
        self.db_path = self.dir / "index.sqlite"
        self.postings_path = self.dir / "postings.json"
        self.offsets_path = self.dir / "offsets.json"
        self.lsh_path = self.dir / "lsh.json"
        self.meta_path = self.dir / "meta.json"
        self.embedder = embedder
        self._meta_loaded = False
        self._loaded = False
        self._postings = None
        self._offsets = None
        self._lsh = None
        self._meta = {}
        self._planes = None
        self._end_offset = 0

    # ---- persistence (SQLite WAL primary; lazy JSON fallback for legacy indexes) ----
    def _load_meta(self):
        if self._meta_loaded:
            return self._meta
        if self.meta_path.exists():
            try:
                self._meta = json.loads(self.meta_path.read_text(encoding="utf-8"))
            except Exception:
                self._meta = {}
        else:
            self._meta = {}
        self._meta_loaded = True
        return self._meta

    def _ensure_offsets_json(self):
        if self._offsets is None:
            self._offsets = (json.loads(self.offsets_path.read_text(encoding="utf-8"))
                             if self.offsets_path.exists() else {})
        return self._offsets

    def _ensure_postings_json(self):
        if self._postings is None:
            self._postings = (json.loads(self.postings_path.read_text(encoding="utf-8"))
                              if self.postings_path.exists() else {})
        return self._postings

    def _ensure_lsh_json(self):
        if self._lsh is None:
            self._lsh = (json.loads(self.lsh_path.read_text(encoding="utf-8"))
                         if self.lsh_path.exists() else {})
        return self._lsh

    def _use_sqlite(self) -> bool:
        return _sqlite_available() and self.db_path.exists()

    def _load(self):
        self._load_meta()
        if self._use_sqlite():
            self._loaded = True
            return
        if self._loaded:
            return
        self._ensure_postings_json()
        self._ensure_offsets_json()
        self._ensure_lsh_json()
        self._loaded = True

    def _connect(self, write=False, init_schema=False):
        import sqlite3
        if write:
            self.dir.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.execute("PRAGMA busy_timeout=10000")
        conn.execute("PRAGMA temp_store=MEMORY")
        if write:
            conn.execute("PRAGMA synchronous=OFF")
            if init_schema:
                conn.execute("PRAGMA journal_mode=WAL")
                conn.executescript(_SQLITE_SCHEMA)
        return conn

    def _remove_db_files(self):
        for suffix in ("", "-wal", "-shm"):
            p = Path(str(self.db_path) + suffix)
            try:
                if p.exists():
                    p.unlink()
            except OSError:
                pass

    def _cleanup_legacy_json(self):
        for p in (self.postings_path, self.offsets_path, self.lsh_path):
            try:
                if p.exists():
                    p.unlink()
            except OSError:
                pass

    # ---- LSH (stdlib sign random projection; deterministic from a stored seed) ----
    def _hyperplanes(self, dim):
        if self._planes is None or len(self._planes[0]) != dim:
            rng = random.Random(self._meta.get("lsh_seed", self.LSH_SEED))
            bits = self._meta.get("lsh_bits", self.LSH_BITS)
            self._planes = [[rng.gauss(0, 1) for _ in range(dim)] for _ in range(bits)]
        return self._planes

    def _signature(self, vec):
        dot = embmod._dot
        bits = 0
        for k, p in enumerate(self._hyperplanes(len(vec))):
            if dot(vec, p) >= 0:
                bits |= (1 << k)
        return bits

    # ---- scan with byte offsets (append-only => offsets are stable) ----
    def _scan(self, start_offset):
        with open(self.tc.rings_path, "rb") as f:
            f.seek(start_offset)
            while True:
                off = f.tell()
                raw = f.readline()
                if not raw:
                    break
                s = raw.strip()
                if not s:
                    continue
                try:
                    ring = json.loads(s)
                except Exception:
                    continue   # tolerate a torn line; verify() reports it
                yield off, ring
            self._end_offset = f.tell()

    def _extract_ring_rows(self, off, ring, offsets_rows, postings_rows, df_counts,
                           lsh_rows, emb_rows, seen_lsh_buckets=None, meta_rows=None):
        idx = ring.get("index")
        if idx is None or idx == 0:        # genesis is identity, not a recall target
            return
        idx = int(idx)
        offsets_rows.append((idx, off, ring.get("ring_hash"), ring.get("ring_type")))
        if meta_rows is not None:
            meta_rows.append(_extract_ring_meta(ring))
        for t in _ring_terms(ring):
            postings_rows.append((t, idx))
            df_counts[t] += 1
        labels = ring.get("payload", {}).get("labels") or {}
        emb = labels.get("embedding")
        if emb:
            # ONE vector space per LSH bank: signatures over vectors from different
            # embedders/models/dims are meaningless neighbours. The bank adopts the
            # first fingerprint it sees (unstamped = legacy default) and foreign
            # vectors are counted but never bucketed.
            fp = labels.get("embedding_fingerprint") or embmod.LEGACY_FINGERPRINT
            bank = self._meta.get("embedding_fingerprint")
            if bank is None:
                self._meta["embedding_fingerprint"] = bank = fp
            if fp == bank:
                sig = self._signature(emb)
                lsh_rows.append((sig, idx))
                if seen_lsh_buckets is not None:
                    seen_lsh_buckets.add(sig)
                emb_rows.append((idx, len(emb), _pack_vec(emb)))
            else:
                self._meta["lsh_skipped_foreign"] = self._meta.get("lsh_skipped_foreign", 0) + 1

    # ---- JSON fallback build / update (for WASM/Pyodide without sqlite3) ----
    def _index_ring_json(self, off, ring):
        idx = ring.get("index")
        if idx is None or idx == 0:
            return
        idx = int(idx)
        key = str(idx)
        if key in self._offsets:
            return
        self._offsets[key] = off
        for t in _ring_terms(ring):
            self._postings.setdefault(t, []).append(idx)
        labels = ring.get("payload", {}).get("labels") or {}
        emb = labels.get("embedding")
        if emb:
            fp = labels.get("embedding_fingerprint") or embmod.LEGACY_FINGERPRINT
            bank = self._meta.get("embedding_fingerprint")
            if bank is None:
                self._meta["embedding_fingerprint"] = bank = fp
            if fp == bank:
                sig = str(self._signature(emb))
                self._lsh.setdefault(sig, []).append(idx)
            else:
                self._meta["lsh_skipped_foreign"] = self._meta.get("lsh_skipped_foreign", 0) + 1

    def _save_json_index(self):
        self.dir.mkdir(parents=True, exist_ok=True)
        _atomic_write(self.postings_path, self._postings)
        _atomic_write(self.offsets_path, self._offsets)
        _atomic_write(self.lsh_path, self._lsh)
        _atomic_write(self.meta_path, self._meta)

    def _build_json(self):
        self.dir.mkdir(parents=True, exist_ok=True)
        self._postings, self._offsets, self._lsh = {}, {}, {}
        self._meta = {
            "backend": "json",
            "schema": 1,
            "lsh_seed": self.LSH_SEED,
            "lsh_bits": self.LSH_BITS,
            "embedding_fingerprint": (embmod.fingerprint_of(self.embedder)
                                      if self.embedder is not None else None),
            "lsh_skipped_foreign": 0,
        }
        self._meta_loaded = True
        self._loaded = True
        self._planes = None
        self._end_offset = 0
        count = 0
        if self.tc.rings_path.exists():
            for off, ring in self._scan(0):
                self._index_ring_json(off, ring)
                count += 1
        head = self.tc._tail_ring()
        self._meta.update({
            "indexed_bytes": self._end_offset,
            "indexed_count": count,
            "head_hash": head.get("ring_hash") if head else None,
            "head_index": head.get("index") if head else None,
            "terms": len(self._postings),
            "lsh_buckets": len(self._lsh),
        })
        self._save_json_index()
        return {"indexed": count, "terms": len(self._postings), "lsh_buckets": len(self._lsh)}

    def _update_json(self):
        self._load_meta()
        if not self._meta or not self.postings_path.exists() or not self.offsets_path.exists():
            return self._build_json()
        indexed_bytes = int(self._meta.get("indexed_bytes", 0))
        if not self.tc.rings_path.exists():
            return self._build_json()
        try:
            file_size = self.tc.rings_path.stat().st_size
        except OSError:
            return self._build_json()
        if file_size < indexed_bytes:
            return self._build_json()
        self._ensure_postings_json()
        self._ensure_offsets_json()
        self._ensure_lsh_json()
        self._loaded = True
        self._end_offset = indexed_bytes
        added = 0
        for off, ring in self._scan(indexed_bytes):
            self._index_ring_json(off, ring)
            added += 1
        if not added:
            if self.stale():
                return self._build_json()
            return {"added": 0}
        head = self.tc._tail_ring()
        self._meta.update({
            "backend": "json",
            "schema": 1,
            "indexed_bytes": self._end_offset,
            "indexed_count": self._meta.get("indexed_count", 0) + added,
            "head_hash": head.get("ring_hash") if head else None,
            "head_index": head.get("index") if head else None,
            "terms": len(self._postings),
            "lsh_buckets": len(self._lsh),
        })
        self._save_json_index()
        return {"added": added}

    # ---- build / update ----
    def build(self):
        """Full rebuild from the chain into the SQLite WAL derived index (falling
        back to JSON when sqlite3 is absent, e.g. minimal WASM/Pyodide runtimes).
        The index is derived — safe to delete and regenerate at any time;
        the chain remains the only source of truth."""
        if not _sqlite_available():
            return self._build_json()
        import sqlite3
        self.dir.mkdir(parents=True, exist_ok=True)
        self._postings, self._offsets, self._lsh = None, None, None
        self._meta = {
            "backend": "sqlite",
            "schema": 3,
            "lsh_seed": self.LSH_SEED,
            "lsh_bits": self.LSH_BITS,
            "embedding_fingerprint": (embmod.fingerprint_of(self.embedder)
                                      if self.embedder is not None else None),
            "lsh_skipped_foreign": 0,
        }
        self._meta_loaded = True
        self._loaded = True
        self._planes = None                  # new bank, possibly new dim -> regrow planes
        self._end_offset = 0

        offsets_rows, postings_rows, lsh_rows, emb_rows, meta_rows = [], [], [], [], []
        df_counts = Counter()
        seen_lsh_buckets = set()
        count = 0
        if self.tc.rings_path.exists():
            for off, ring in self._scan(0):
                self._extract_ring_rows(off, ring, offsets_rows, postings_rows,
                                        df_counts, lsh_rows, emb_rows, seen_lsh_buckets,
                                        meta_rows=meta_rows)
                count += 1

        for attempt in range(2):
            conn = None
            try:
                conn = self._connect(write=True, init_schema=True)
                with conn:
                    conn.execute("DELETE FROM offsets")
                    conn.execute("DELETE FROM postings")
                    conn.execute("DELETE FROM term_df")
                    conn.execute("DELETE FROM lsh")
                    conn.execute("DELETE FROM embeddings")
                    conn.execute("DELETE FROM ring_meta")
                    if offsets_rows:
                        conn.executemany(
                            "INSERT OR REPLACE INTO offsets (ring_idx, byte_offset, ring_hash, ring_type) VALUES (?, ?, ?, ?)",
                            offsets_rows,
                        )
                    if postings_rows:
                        conn.executemany(
                            "INSERT OR IGNORE INTO postings (term, ring_idx) VALUES (?, ?)",
                            postings_rows,
                        )
                    if df_counts:
                        conn.executemany(
                            "INSERT INTO term_df (term, df) VALUES (?, ?)",
                            df_counts.items(),
                        )
                    if lsh_rows:
                        conn.executemany(
                            "INSERT OR IGNORE INTO lsh (bucket, ring_idx) VALUES (?, ?)",
                            lsh_rows,
                        )
                    if emb_rows:
                        conn.executemany(
                            "INSERT OR REPLACE INTO embeddings (ring_idx, dim, vec) VALUES (?, ?, ?)",
                            emb_rows,
                        )
                    if meta_rows:
                        conn.executemany(
                            "INSERT OR REPLACE INTO ring_meta "
                            "(ring_idx, item_id, modality, ts, date_ymd, epoch, location, state_tag, degenerated, has_sensor, sensor_json, entities_json) "
                            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            meta_rows,
                        )
                break
            except sqlite3.DatabaseError:
                if conn is not None:
                    try:
                        conn.close()
                    except Exception:
                        pass
                    conn = None
                if attempt == 0:
                    self._remove_db_files()
                    continue
                raise
            finally:
                if conn is not None:
                    conn.close()

        head = self.tc._tail_ring()
        terms_count = len(df_counts)
        lsh_count = len(seen_lsh_buckets)
        self._meta.update({
            "indexed_bytes": self._end_offset,
            "indexed_count": count,
            "head_hash": head.get("ring_hash") if head else None,
            "head_index": head.get("index") if head else None,
            "terms": terms_count,
            "lsh_buckets": lsh_count,
        })
        _atomic_write(self.meta_path, self._meta)
        self._cleanup_legacy_json()
        return {"indexed": count, "terms": terms_count, "lsh_buckets": lsh_count}

    def update(self):
        """Index only the rings appended since the last build — true O(new) via
        SQLite WAL append without re-reading or rewriting the existing index."""
        if not _sqlite_available():
            return self._update_json()
        import sqlite3
        self._load_meta()
        if not self._meta or not self.db_path.exists() or int(self._meta.get("schema", 0)) < 3:
            return self.build()
        indexed_bytes = int(self._meta.get("indexed_bytes", 0))
        if not self.tc.rings_path.exists():
            return self.build()
        try:
            file_size = self.tc.rings_path.stat().st_size
        except OSError:
            return self.build()
        if file_size < indexed_bytes:
            # Chain was rolled back / truncated — rebuild derived index cleanly.
            return self.build()

        self._end_offset = indexed_bytes
        offsets_rows, postings_rows, lsh_rows, emb_rows, meta_rows = [], [], [], [], []
        df_counts = Counter()
        added = 0
        for off, ring in self._scan(indexed_bytes):
            self._extract_ring_rows(off, ring, offsets_rows, postings_rows,
                                    df_counts, lsh_rows, emb_rows, meta_rows=meta_rows)
            added += 1
        if not added:
            if self.stale():
                return self.build()
            return {"added": 0}

        conn = None
        try:
            conn = self._connect(write=True, init_schema=True)
            with conn:
                if offsets_rows:
                    conn.executemany(
                        "INSERT OR REPLACE INTO offsets (ring_idx, byte_offset, ring_hash, ring_type) VALUES (?, ?, ?, ?)",
                        offsets_rows,
                    )
                if postings_rows:
                    conn.executemany(
                        "INSERT OR IGNORE INTO postings (term, ring_idx) VALUES (?, ?)",
                        postings_rows,
                    )
                if df_counts:
                    conn.executemany(
                        "INSERT INTO term_df (term, df) VALUES (?, ?) "
                        "ON CONFLICT(term) DO UPDATE SET df = df + excluded.df",
                        df_counts.items(),
                    )
                if lsh_rows:
                    conn.executemany(
                        "INSERT OR IGNORE INTO lsh (bucket, ring_idx) VALUES (?, ?)",
                        lsh_rows,
                    )
                if emb_rows:
                    conn.executemany(
                        "INSERT OR REPLACE INTO embeddings (ring_idx, dim, vec) VALUES (?, ?, ?)",
                        emb_rows,
                    )
                if meta_rows:
                    conn.executemany(
                        "INSERT OR REPLACE INTO ring_meta "
                        "(ring_idx, item_id, modality, ts, date_ymd, epoch, location, state_tag, degenerated, has_sensor, sensor_json, entities_json) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        meta_rows,
                    )
            if df_counts or "terms" not in self._meta:
                terms_count = conn.execute("SELECT COUNT(*) FROM term_df").fetchone()[0]
            else:
                terms_count = int(self._meta.get("terms", 0))
            if lsh_rows or "lsh_buckets" not in self._meta:
                lsh_count = conn.execute("SELECT COUNT(DISTINCT bucket) FROM lsh").fetchone()[0]
            else:
                lsh_count = int(self._meta.get("lsh_buckets", 0))
        except sqlite3.DatabaseError:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
                conn = None
            return self.build()
        finally:
            if conn is not None:
                conn.close()

        head = self.tc._tail_ring()
        self._meta.update({
            "backend": "sqlite",
            "schema": 3,
            "indexed_bytes": self._end_offset,
            "indexed_count": self._meta.get("indexed_count", 0) + added,
            "head_hash": head.get("ring_hash") if head else None,
            "head_index": head.get("index") if head else None,
            "terms": terms_count,
            "lsh_buckets": lsh_count,
        })
        _atomic_write(self.meta_path, self._meta)
        return {"added": added}

    def stale(self):
        self._load_meta()
        head = self.tc._tail_ring()
        cur = head.get("ring_hash") if head else None
        return self._meta.get("head_hash") != cur

    def ensure_current(self):
        """Lazily bring the index to the chain head (build if absent, else incremental).
        A bank built for a different embedder's vector space is rebuilt, not patched —
        the index is derived, so a rebuild is always safe and always sound."""
        self._load_meta()
        has_index = (self._use_sqlite() if _sqlite_available()
                     else (self.postings_path.exists() and self.offsets_path.exists()))
        if not self._meta or not has_index:
            return self.build()
        if self.embedder is not None:
            bank = self._meta.get("embedding_fingerprint")
            if bank is not None and bank != embmod.fingerprint_of(self.embedder):
                return self.build()
        if self.stale():
            return self.update()
        return {"added": 0}

    # ---- search (SUB-LINEAR: touches only query-term postings + LSH neighbours) ----
    def search(self, query_text, context="", query_embedding=None, limit=300,
               query_fingerprint=None):
        """Return a candidate list of ring indices — NOT ranked by relevance (that is
        recall.py's and the model's job). Sub-linear in chain height: it visits only
        the postings lists of the query's terms (skipping non-selective ones) and the
        LSH buckets near the query embedding, never all n rings."""
        self._load_meta()
        scores = Counter()
        qtoks = set(_toks(query_text + " " + context))
        qtoks |= {fold(t) for t in qtoks}   # v3.15 query-side folding (verbatim kept too)

        if query_embedding and query_fingerprint:
            bank = self._meta.get("embedding_fingerprint")
            if bank is not None and query_fingerprint != bank:
                query_embedding = None       # foreign space: LSH neighbours would be noise;
                #                              the lexical postings still serve the query

        if self._use_sqlite():
            conn = self._connect(write=False)
            try:
                if qtoks:
                    df_map = {}
                    for chunk in _chunked(qtoks):
                        ph = ",".join("?" for _ in chunk)
                        for term, df in conn.execute(
                                f"SELECT term, df FROM term_df WHERE term IN ({ph})", chunk):
                            if 0 < df <= self.DF_CAP:
                                df_map[term] = df
                    if df_map:
                        by_term = {}
                        for chunk in _chunked(df_map.keys()):
                            ph = ",".join("?" for _ in chunk)
                            for term, idx in conn.execute(
                                    f"SELECT term, ring_idx FROM postings WHERE term IN ({ph}) "
                                    f"ORDER BY ring_idx ASC", chunk):
                                by_term.setdefault(term, []).append(idx)
                        for t in qtoks:
                            posting = by_term.get(t)
                            if not posting or len(posting) > self.DF_CAP:
                                continue
                            w = 1.0 + 1.0 / math.log(2 + len(posting))
                            for idx in posting:
                                scores[idx] += w
                if query_embedding:
                    sig = self._signature(query_embedding)
                    nbits = self._meta.get("lsh_bits", self.LSH_BITS)
                    buckets = [sig] + [sig ^ (1 << k) for k in range(nbits)]
                    by_bucket = {}
                    for chunk in _chunked(buckets):
                        ph = ",".join("?" for _ in chunk)
                        for b, idx in conn.execute(
                                f"SELECT bucket, ring_idx FROM lsh WHERE bucket IN ({ph}) "
                                f"ORDER BY ring_idx ASC", chunk):
                            by_bucket.setdefault(b, []).append(idx)
                    for b in buckets:
                        for idx in by_bucket.get(b, ()):
                            scores[idx] += 0.5
            finally:
                conn.close()
            return [idx for idx, _ in scores.most_common(limit)]

        # JSON fallback (WASM/Pyodide without sqlite3, or legacy pre-SQLite indexes)
        postings = self._ensure_postings_json()
        for t in qtoks:
            posting = postings.get(t)
            if not posting or len(posting) > self.DF_CAP:   # missing or non-selective -> skip
                continue
            w = 1.0 + 1.0 / math.log(2 + len(posting))      # rarer term -> slightly higher weight
            for idx in posting:
                scores[idx] += w
        if query_embedding:
            lsh = self._ensure_lsh_json()
            sig = self._signature(query_embedding)
            nbits = self._meta.get("lsh_bits", self.LSH_BITS)
            for b in [sig] + [sig ^ (1 << k) for k in range(nbits)]:   # exact + Hamming-1 buckets
                for idx in lsh.get(str(b), []):
                    scores[idx] += 0.5
        return [idx for idx, _ in scores.most_common(limit)]

    def fetch(self, indices):
        """Load specific rings by index via the offset map — O(k) seek-reads, never a
        full scan. Returns rings in chain order."""
        if not indices or not self.tc.rings_path.exists():
            return []
        ids = sorted({int(x) for x in indices})
        off_map = {}
        if self._use_sqlite():
            conn = self._connect(write=False)
            try:
                for chunk in _chunked(ids):
                    ph = ",".join("?" for _ in chunk)
                    for ridx, boff in conn.execute(
                            f"SELECT ring_idx, byte_offset FROM offsets WHERE ring_idx IN ({ph})",
                            chunk):
                        off_map[ridx] = boff
            finally:
                conn.close()
        else:
            offsets = self._ensure_offsets_json()
            for idx in ids:
                off = offsets.get(str(idx))
                if off is not None:
                    off_map[idx] = off

        if not off_map:
            return []
        out = []
        with open(self.tc.rings_path, "rb") as f:
            for idx in ids:
                off = off_map.get(idx)
                if off is None:
                    continue
                f.seek(off)
                raw = f.readline()
                try:
                    out.append(json.loads(raw))
                except Exception:
                    continue
        return out

    def get_embeddings(self, indices=None):
        """Load packed float64 embeddings from the derived SQLite sidecar in O(k)
        without parsing full ring JSON. Returns {ring_idx: array('d')}."""
        if not self._use_sqlite():
            return {}
        out = {}
        conn = self._connect(write=False)
        try:
            if indices is None:
                for ridx, blob in conn.execute("SELECT ring_idx, vec FROM embeddings"):
                    out[ridx] = _unpack_vec(blob)
            else:
                ids = sorted({int(x) for x in indices})
                for chunk in _chunked(ids):
                    ph = ",".join("?" for _ in chunk)
                    for ridx, blob in conn.execute(
                            f"SELECT ring_idx, vec FROM embeddings WHERE ring_idx IN ({ph})",
                            chunk):
                        out[ridx] = _unpack_vec(blob)
        finally:
            conn.close()
        return out

    def candidates(self, query_text, context="", query_embedding=None, limit=300,
                   query_fingerprint=None):
        """Convenience: search + fetch -> the candidate rings recall.py will judge."""
        return self.fetch(self.search(query_text, context, query_embedding, limit,
                                      query_fingerprint=query_fingerprint))

    def similar_to(self, anchor_indices, limit=30, mode="max"):
        """E28: Zero-API Ring-to-Ring semantic neighborhood expansion over local SQLite embeddings."""
        self.ensure_current()
        anchors = [int(a) for a in (anchor_indices or [])]
        if not anchors or not self._use_sqlite():
            return []
        embs = self.get_embeddings()
        anc_vecs = []
        for a in anchors:
            v = embs.get(a)
            if v is not None and len(v) > 0:
                n = math.sqrt(sum(x * x for x in v))
                if n > 0:
                    anc_vecs.append([x / n for x in v])
        if not anc_vecs:
            return []
        dim = len(anc_vecs[0])
        if mode == "centroid" and len(anc_vecs) > 1:
            c = [sum(v[j] for v in anc_vecs) / len(anc_vecs) for j in range(dim)]
            cn = math.sqrt(sum(x * x for x in c))
            if cn > 0:
                anc_vecs = [[x / cn for x in c]]
        scored = []
        for ridx, vec in embs.items():
            if len(vec) != dim:
                continue
            vn = math.sqrt(sum(x * x for x in vec))
            if vn <= 0:
                continue
            best = max(sum(vec[j] * av[j] for j in range(dim)) / vn for av in anc_vecs)
            scored.append((ridx, round(best, 5)))
        scored.sort(key=lambda x: (-x[1], x[0]))
        return scored[:limit]

    def facet_locations(self, filter_text="", start="", end=""):
        """E25 + E34: Hierarchical country-first + admin-chain geo-temporal facet aggregation."""
        self.ensure_current()
        if not self._use_sqlite():
            return {"countries": {}, "total_rings": 0}
        sql = "SELECT ring_idx, date_ymd, location FROM ring_meta WHERE location != ''"
        params = []
        if start:
            sql += " AND date_ymd >= ?"
            params.append(start)
        if end:
            sql += " AND date_ymd <= ?"
            params.append(end)
        if filter_text:
            sql += " AND LOWER(location) LIKE ?"
            params.append(f"%{filter_text.lower()}%")
        sql += " ORDER BY date_ymd, ring_idx"
        countries = {}
        total = 0
        conn = self._connect(write=False)
        try:
            for ridx, d, loc in conn.execute(sql, params):
                total += 1
                parts = [p.strip() for p in loc.split(",") if p.strip()]
                ctry = parts[-1] if parts else loc
                entry = countries.setdefault(ctry, {"count": 0, "dates": set(), "places": Counter(), "sample_rings": []})
                entry["count"] += 1
                if d:
                    entry["dates"].add(d)
                if len(parts) >= 2:
                    for mid in parts[max(0, len(parts) - 4):-1]:
                        if not re.match(r"^\d[\d -]{2,9}$", mid):
                            entry["places"][mid] += 1
                if len(entry["sample_rings"]) < 5:
                    entry["sample_rings"].append(ridx)
        finally:
            conn.close()
        out = {}
        for ctry, info in sorted(countries.items(), key=lambda kv: (-kv[1]["count"], kv[0])):
            ds = sorted(info["dates"])
            out[ctry] = {
                "count": info["count"],
                "first_date": ds[0] if ds else "",
                "last_date": ds[-1] if ds else "",
                "distinct_days": len(ds),
                "top_places": [p for p, _ in info["places"].most_common(12)],
                "sample_rings": info["sample_rings"],
            }
        return {"countries": out, "total_rings": total}

    def sweep_range(self, start="", end="", modality=None, location_contains=""):
        """E29: Lossless date-window sweep (no silent top-k cap) with degeneration, sensor, and state tags."""
        self.ensure_current()
        if not self._use_sqlite():
            return []
        sql = (
            "SELECT ring_idx, item_id, modality, ts, date_ymd, epoch, location, state_tag, degenerated, has_sensor "
            "FROM ring_meta WHERE 1=1"
        )
        params = []
        if start:
            sql += " AND date_ymd >= ?"
            params.append(start)
        if end:
            sql += " AND date_ymd <= ?"
            params.append(end)
        if modality:
            sql += " AND modality = ?"
            params.append(modality)
        if location_contains:
            sql += " AND LOWER(location) LIKE ?"
            params.append(f"%{location_contains.lower()}%")
        sql += " ORDER BY epoch, ring_idx"
        conn = self._connect(write=False)
        rows = []
        try:
            for r in conn.execute(sql, params):
                rows.append({
                    "ring_idx": r[0], "item_id": r[1], "modality": r[2], "ts": r[3],
                    "date": r[4], "epoch": r[5], "location": r[6], "state_tag": r[7],
                    "degenerated": bool(r[8]), "has_sensor": bool(r[9]),
                })
        finally:
            conn.close()
        return rows

    def field_grep(self, pattern, fields=None, start="", end="", limit=200):
        """E29: Regex search strictly scoped to specified payload fields (excluding location_name noise by default)."""
        self.ensure_current()
        rx = re.compile(pattern, re.I)
        target_fields = list(fields or ("summary", "text", "short_text", "caption", "short_caption", "ocr_text", "detail", "tags"))
        swept = self.sweep_range(start=start, end=end) if (start or end) else None
        if swept is not None:
            rings = self.fetch([r["ring_idx"] for r in swept])
        else:
            rings = [r for r in self.tc.load() if r.get("index", 0) > 0]
        hits_out = []
        for r in rings:
            pl = r.get("payload") or {}
            blob = "\n".join(str(pl.get(f, "")) for f in target_fields if pl.get(f))
            if rx.search(blob):
                hits_out.append({
                    "ring_idx": r.get("index"),
                    "item_id": pl.get("item_id") or pl.get("id") or f"ring_{r.get('index')}",
                    "ts": pl.get("timestamp") or r.get("timestamp") or "",
                    "snippet": blob.replace("\n", " ")[:180],
                })
                if len(hits_out) >= limit:
                    break
        return hits_out

    def burst_siblings(self, anchor_indices, window_sec=120):
        """E29 + E34: Return all rings within +/- window_sec of anchor rings, flagging <=30s tight burst clusters."""
        self.ensure_current()
        if not anchor_indices or not self._use_sqlite():
            return []
        anchors = sorted({int(a) for a in anchor_indices})
        conn = self._connect(write=False)
        found = {}
        try:
            ph = ",".join("?" for _ in anchors)
            anc_eps = [r[0] for r in conn.execute(f"SELECT epoch FROM ring_meta WHERE ring_idx IN ({ph}) AND epoch > 0", anchors)]
            for ep in anc_eps:
                for r in conn.execute(
                    "SELECT ring_idx, item_id, modality, ts, epoch, location, degenerated "
                    "FROM ring_meta WHERE epoch BETWEEN ? AND ? ORDER BY epoch, ring_idx",
                    (ep - int(window_sec), ep + int(window_sec)),
                ):
                    delta = abs(r[4] - ep)
                    prev = found.get(r[0])
                    if prev is None or delta < prev["delta_sec"]:
                        found[r[0]] = {
                            "ring_idx": r[0], "item_id": r[1], "modality": r[2], "ts": r[3],
                            "epoch": r[4], "location": r[5], "degenerated": bool(r[6]),
                            "is_anchor": r[0] in anchors, "delta_sec": delta,
                            "tight_30s_burst": delta <= 30,
                        }
        finally:
            conn.close()
        return sorted(found.values(), key=lambda x: (x["epoch"], x["ring_idx"]))

    def supersession_lineage(self, query_text, limit=30):
        """E18: Return chronological supersession state transitions (CONFIRMED / AMENDED / CANCELLED) for matching rings."""
        self.ensure_current()
        cand_ids = self.search(query_text, limit=max(limit * 3, 60))
        if not cand_ids or not self._use_sqlite():
            return []
        conn = self._connect(write=False)
        rows = []
        try:
            ph = ",".join("?" for _ in cand_ids)
            for r in conn.execute(
                f"SELECT ring_idx, item_id, modality, ts, epoch, state_tag, degenerated "
                f"FROM ring_meta WHERE ring_idx IN ({ph}) ORDER BY epoch, ring_idx",
                cand_ids,
            ):
                rows.append({
                    "ring_idx": r[0], "item_id": r[1], "modality": r[2], "ts": r[3],
                    "epoch": r[4], "state_tag": r[5], "degenerated": bool(r[6]),
                })
        finally:
            conn.close()
        return rows[:limit]

    def status(self):
        self._load_meta()
        head = self.tc._tail_ring()
        terms_count = self._meta.get("terms")
        lsh_count = self._meta.get("lsh_buckets")
        if (terms_count is None or lsh_count is None):
            if self._use_sqlite():
                conn = self._connect(write=False)
                try:
                    if terms_count is None:
                        terms_count = conn.execute("SELECT COUNT(*) FROM term_df").fetchone()[0]
                    if lsh_count is None:
                        lsh_count = conn.execute("SELECT COUNT(DISTINCT bucket) FROM lsh").fetchone()[0]
                finally:
                    conn.close()
            else:
                terms_count = len(self._ensure_postings_json())
                lsh_count = len(self._ensure_lsh_json())
        return {"indexed_count": self._meta.get("indexed_count"),
                "indexed_head": self._meta.get("head_index"),
                "chain_head": head.get("index") if head else None,
                "terms": terms_count,
                "lsh_buckets": lsh_count,
                "embedding_fingerprint": self._meta.get("embedding_fingerprint"),
                "lsh_skipped_foreign": self._meta.get("lsh_skipped_foreign", 0),
                "stale": self.stale(),
                "backend": self._meta.get("backend", "json" if self.postings_path.exists() else "none"),
                "dir": str(self.dir)}


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def cmd_build(args):
    r = Hippocampus(args.root).build()
    print(f"built hippocampal index: {r['indexed']} rings, {r['terms']} terms, {r['lsh_buckets']} lsh buckets")


def cmd_update(args):
    r = Hippocampus(args.root).update()
    print(f"index updated: +{r.get('added', 0)} rings (incremental)")


def cmd_search(args):
    h = Hippocampus(args.root)
    h.ensure_current()
    ids = h.search(args.query, args.context or "", limit=args.limit)
    print(f"{len(ids)} candidate ring(s) (sub-linear; model still judges relevance):")
    print("  " + ", ".join(f"#{i}" for i in ids[:40]) + (" …" if len(ids) > 40 else ""))


def cmd_similar(args):
    h = Hippocampus(args.root)
    res = h.similar_to(args.anchors, limit=args.limit, mode=args.mode)
    print(f"{len(res)} similar ring(s) (zero-API local cosine, mode={args.mode}):")
    for ridx, sc in res:
        print(f"  #{ridx:<6d}  sim={sc:.4f}")


def cmd_facets(args):
    h = Hippocampus(args.root)
    res = h.facet_locations(filter_text=args.filter or "", start=args.start or "", end=args.end or "")
    print(f"geo-temporal facets ({res['total_rings']} located ring(s), {len(res['countries'])} top region/country groups):")
    for ctry, info in res["countries"].items():
        places = ", ".join(info["top_places"][:8])
        print(f"  {ctry} ({info['count']} rings, {info['first_date']}..{info['last_date']}): {places}")


def cmd_sweep(args):
    h = Hippocampus(args.root)
    rows = h.sweep_range(start=args.start or "", end=args.end or "",
                         modality=args.modality, location_contains=args.location or "")
    print(f"lossless sweep ({len(rows)} ring(s)):")
    for r in rows:
        flags = []
        if r["state_tag"] and r["state_tag"] != "NEUTRAL":
            flags.append(r["state_tag"])
        if r["degenerated"]:
            flags.append("DEGENERATED")
        if r["has_sensor"]:
            flags.append("SENSOR")
        ftag = f" [{' '.join(flags)}]" if flags else ""
        print(f"  #{r['ring_idx']:<6d} | {r['item_id']} | {r['modality']:6s} | {r['ts'][:19]}{ftag} | {r['location'][:55]}")


def cmd_field_grep(args):
    h = Hippocampus(args.root)
    flds = [x.strip() for x in args.fields.split(",") if x.strip()] if args.fields else None
    rows = h.field_grep(args.pattern, fields=flds, start=args.start or "", end=args.end or "", limit=args.limit)
    print(f"field-grep ({len(rows)} match(es)):")
    for r in rows:
        print(f"  #{r['ring_idx']:<6d} | {r['item_id']} | {str(r['ts'])[:19]} | {r['snippet']}")


def cmd_burst(args):
    h = Hippocampus(args.root)
    rows = h.burst_siblings(args.anchors, window_sec=args.window)
    print(f"burst siblings (+/-{args.window}s -> {len(rows)} ring(s)):")
    for r in rows:
        mark = "*" if r["is_anchor"] else ("~" if r["tight_30s_burst"] else " ")
        print(f"  {mark} #{r['ring_idx']:<6d} | {r['item_id']} | {r['ts'][:19]} (dt={r['delta_sec']}s) | {r['location'][:50]}")


def cmd_lineage(args):
    h = Hippocampus(args.root)
    rows = h.supersession_lineage(args.query, limit=args.limit)
    print(f"supersession lineage ({len(rows)} ring(s), chronological):")
    for r in rows:
        deg = " [DEGENERATED]" if r["degenerated"] else ""
        print(f"  #{r['ring_idx']:<6d} | {r['item_id']} | {r['ts'][:19]} | {r['state_tag']}{deg}")


def cmd_status(args):
    st = Hippocampus(args.root).status()
    print(f"indexed_count: {st['indexed_count']}   indexed_head: {st['indexed_head']}   "
          f"chain_head: {st['chain_head']}   stale: {st['stale']}")
    print(f"terms: {st['terms']}   lsh_buckets: {st['lsh_buckets']}   "
          f"vector space: {st['embedding_fingerprint'] or '-'}"
          + (f"   (foreign vectors skipped: {st['lsh_skipped_foreign']})"
             if st['lsh_skipped_foreign'] else ""))
    print(f"dir: {st['dir']}")


def build_parser():
    import argparse
    default_root = Path(__file__).resolve().parent
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", type=Path, default=default_root)
    p = argparse.ArgumentParser(description="Hippocampus — persistent, rebuildable recall index over the Timechain.")
    sub = p.add_subparsers(dest="cmd", required=True)

    pb = sub.add_parser("build", parents=[common], help="(re)build the index from the chain (derived; safe to delete)")
    pb.set_defaults(func=cmd_build)
    pu = sub.add_parser("update", parents=[common], help="incrementally index rings appended since last build — O(new)")
    pu.set_defaults(func=cmd_update)
    ps = sub.add_parser("search", parents=[common], help="sub-linear candidate shortlist for a query (ids only)")
    ps.add_argument("query")
    ps.add_argument("--context", default=None)
    ps.add_argument("--limit", type=int, default=300)
    ps.set_defaults(func=cmd_search)
    psim = sub.add_parser("similar", parents=[common], help="zero-API local cosine expansion from anchor ring indices")
    psim.add_argument("anchors", type=int, nargs="+")
    psim.add_argument("--limit", type=int, default=30)
    psim.add_argument("--mode", choices=("max", "centroid"), default="max")
    psim.set_defaults(func=cmd_similar)
    pfac = sub.add_parser("facets", parents=[common], help="hierarchical geo-temporal location facets")
    pfac.add_argument("--filter", default="")
    pfac.add_argument("--start", default="")
    pfac.add_argument("--end", default="")
    pfac.set_defaults(func=cmd_facets)
    psw = sub.add_parser("sweep", parents=[common], help="lossless date-window sweep with state/sensor/degeneration badges")
    psw.add_argument("--start", default="")
    psw.add_argument("--end", default="")
    psw.add_argument("--modality", default=None)
    psw.add_argument("--location", default="")
    psw.set_defaults(func=cmd_sweep)
    pfg = sub.add_parser("field-grep", parents=[common], help="regex search scoped strictly to chosen payload fields")
    pfg.add_argument("pattern")
    pfg.add_argument("--fields", default="")
    pfg.add_argument("--start", default="")
    pfg.add_argument("--end", default="")
    pfg.add_argument("--limit", type=int, default=200)
    pfg.set_defaults(func=cmd_field_grep)
    pbu = sub.add_parser("burst", parents=[common], help="find +/- window_sec burst siblings around anchor ring indices")
    pbu.add_argument("anchors", type=int, nargs="+")
    pbu.add_argument("--window", type=int, default=120)
    pbu.set_defaults(func=cmd_burst)
    plin = sub.add_parser("lineage", parents=[common], help="chronological supersession state lineage for a query")
    plin.add_argument("query")
    plin.add_argument("--limit", type=int, default=30)
    plin.set_defaults(func=cmd_lineage)
    pst = sub.add_parser("status", parents=[common], help="index health: indexed height vs chain head, staleness, sizes")
    pst.set_defaults(func=cmd_status)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
