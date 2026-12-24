"""Performance: how a score is played, kept separate from what the score says.

``perform(arrangement, config)`` turns an arrangement and a ``PerformanceConfig`` into a ``Performance``, and
``write_midi(performance, path)`` saves it as a Standard MIDI File. Performing never changes the score, its schema or
its hash. The order in which effects apply is documented in ``common_studio.perform.pipeline``.
"""

from .config import PerformanceConfig
from .midi import TICKS_PER_BEAT, midi_bytes, write_midi
from .model import PerformedNote, PerformedPart, Performance
from .pipeline import PIPELINE, perform

__all__ = [
    "PIPELINE", "PerformanceConfig", "Performance", "PerformedNote", "PerformedPart", "TICKS_PER_BEAT",
    "midi_bytes", "perform", "write_midi",
]
