"""Soil Physics Universe: governing equations of soil physics that people and AI can read, run, and connect."""
from .core import Equation, Result, Universe, UniverseError, Variable, load
from .units import convert

__version__ = "0.1.0"
__all__ = ["Equation", "Result", "Universe", "UniverseError", "Variable", "convert", "load", "__version__"]
