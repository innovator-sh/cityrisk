"""Named, stable random streams (research.md §0.2; defects.md D-018, D-102).

``stream(seed, name)`` returns ``numpy.random.default_rng([seed, crc32(name)])``. numpy rejects
strings inside a seed list, and Python's ``hash()`` is salted per process, so names are mapped with
``zlib.crc32``. Independent names give independent streams: adding draws to one stream never shifts
another. ``engine/rng.py`` (P2) re-exports this function.
"""

from __future__ import annotations

import zlib

import numpy as np


def stream_id(name: str) -> int:
    return zlib.crc32(name.encode("utf-8"))


def stream(seed: int, name: str) -> np.random.Generator:
    return np.random.default_rng([seed, stream_id(name)])
