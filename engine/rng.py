"""Named random streams for the engine: re-export of ``cityrisk.rng`` (defects.md D-018, D-102)."""

from cityrisk.rng import stream, stream_id

__all__ = ["stream", "stream_id"]
