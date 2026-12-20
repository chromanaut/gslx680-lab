"""Shared paths for repository data and replay templates."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
TEMPLATES = ROOT / "lab" / "templates"
