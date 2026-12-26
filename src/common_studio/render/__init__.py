"""Rendering: turning a performance into audio, one stem per part."""

from .synth import MAX_RENDER_SECONDS, Synthesis, synthesise

__all__ = ["MAX_RENDER_SECONDS", "Synthesis", "synthesise"]
