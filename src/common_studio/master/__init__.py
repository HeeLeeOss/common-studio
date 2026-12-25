"""Mastering: gain and limiting that bring a mix to an integrated loudness target under a true-peak ceiling."""

from .config import MasterConfig
from .mastering import MasterResult, master

__all__ = ["MasterConfig", "MasterResult", "master"]
