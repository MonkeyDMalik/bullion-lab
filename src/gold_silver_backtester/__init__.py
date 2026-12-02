"""Small research backtester. No live trading or broker connections."""

__version__ = "0.1.0"

from .data import load_minutes, resample_closed
from .execution import simulate

__all__ = ["load_minutes", "resample_closed", "simulate", "__version__"]
