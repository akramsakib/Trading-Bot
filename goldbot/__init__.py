"""Gold 15-minute signal monitor package.

Kimi chooses an informational BUY/SELL/STAND ASIDE verdict. The package never
places orders or connects to a broker.
"""

from .engine import Bar, DataError, StaleDataError, analyse

__all__ = ["Bar", "DataError", "StaleDataError", "analyse"]
