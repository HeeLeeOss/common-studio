"""The project's own meters: integrated loudness and true peak, after ITU-R BS.1770, in pure Python.

Both take one sample sequence per channel (one for mono, left and right for stereo), at 48 kHz with
full scale at 1.0.
"""

from .loudness import integrated_loudness
from .signal import SAMPLE_RATE
from .true_peak import true_peak

__all__ = ["SAMPLE_RATE", "integrated_loudness", "true_peak"]
