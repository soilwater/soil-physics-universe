"""Soil Physics Universe: tested equations of soil physics and the links between them."""
from .core import Equation, Result, Universe, UniverseError, Variable, load
from .units import convert

__version__ = "0.1.0"
__all__ = ["Equation", "Result", "Universe", "UniverseError", "Variable", "convert", "load", "__version__"]
