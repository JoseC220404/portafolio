"""Puente entre URLs crudas y features del modelo."""

import sys
from pathlib import Path

ML_DIR = Path(__file__).parent.parent / "ml"
sys.path.insert(0, str(ML_DIR))

from preprocess import extract_features  # 

def extract_vector(url: str) -> dict:
    return extract_features(url)