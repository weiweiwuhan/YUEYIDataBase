"""Stable project paths; moving code must never create another data directory."""
from pathlib import Path

PROJECT_ROOT=Path(__file__).resolve().parent.parent
STATIC_ROOT=PROJECT_ROOT/'static'
SCHEMA_ROOT=PROJECT_ROOT/'schemas'
EXAMPLE_ROOT=PROJECT_ROOT/'examples'
DOCS_ROOT=PROJECT_ROOT/'docs'
