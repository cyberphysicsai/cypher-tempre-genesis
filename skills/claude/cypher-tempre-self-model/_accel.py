#!/usr/bin/env python3
# Copyright (c) 2026 cyberphysicsai. MIT License.
"""_accel — Optional native accelerator shim with 100% pure-stdlib fallback.

If an optional native extension module `_ct_fast` (e.g. a pip-installed Rust/PyO3
or C accelerator) is present in the environment, its mathematically identical
primitives are bound directly with zero dispatch overhead. Otherwise (the default
zero-dependency install), the fastest pure-stdlib primitives (`math.sumprod`,
`hashlib.sha256`, `lru_cache`d `hashlib.blake2b`) are bound directly.

Pure stdlib. Python 3.8+. No network, no subprocess, no dynamic exec.
"""

from __future__ import annotations

from functools import lru_cache
import hashlib
import math
import operator

_SUMPROD = getattr(math, "sumprod", None)


def _stdlib_dot(a, b):
    if _SUMPROD is not None:
        return _SUMPROD(a, b)
    return sum(map(operator.mul, a, b))


def _stdlib_sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@lru_cache(maxsize=65536)
def _stdlib_blake2b_u64(feat: str) -> int:
    return int.from_bytes(hashlib.blake2b(feat.encode(), digest_size=8).digest(), "big")


try:
    import _ct_fast as _native  # type: ignore[import-not-found]
except ImportError:
    _native = None

BACKEND = "native" if _native is not None else "stdlib"
dot = getattr(_native, "dot", None) or _stdlib_dot
sha256_hex = getattr(_native, "sha256_hex", None) or _stdlib_sha256_hex
blake2b_u64 = getattr(_native, "blake2b_u64", None) or _stdlib_blake2b_u64
hash_embed = getattr(_native, "hash_embed", None)


def backend_info() -> dict:
    """Inspect active accelerator backend without side effects."""
    return {
        "backend": BACKEND,
        "module": "_ct_fast" if _native is not None else "stdlib",
        "sumprod": _SUMPROD is not None,
        "has_hash_embed": hash_embed is not None,
    }
