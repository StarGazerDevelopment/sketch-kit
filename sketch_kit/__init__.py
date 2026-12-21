"""Dependency-free probabilistic data structures: Bloom, HyperLogLog, Count-Min (stdlib only)."""
from .sketches import BloomFilter, CountMinSketch, HyperLogLog  # noqa: F401

__version__ = "1.0.0"
