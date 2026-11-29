"""Descarga del dataset PhiUSIIL (UCI) de forma idempotente.

Uso: cd backend && python data/download.py
"""

import shutil
import tempfile
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

DATA_URL = (
    "https://archive.ics.uci.edu/static/public/967/"
    "phiusiil+phishing+url+dataset.zip"
)
DATA_DIR = Path(__file__).parent
CSV_NAME = "PhiUSIIL_Phishing_URL_Dataset.csv"


def download_dataset(dest: Path = DATA_DIR / CSV_NAME, url: str = DATA_URL) -> Path:
    """Devuelve la ruta al CSV; no descarga nada si ya existe."""
    if dest.exists() and dest.stat().st_size > 0:
        print(f"Dataset ya presente: {dest} ({dest.stat().st_size / 1e6:.1f} MB)")
        return dest

    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        zip_path = Path(tmp) / "dataset.zip"
        print(f"Descargando {url} ...")
        with urlopen(url, timeout=300) as response, zip_path.open("wb") as output:
            shutil.copyfileobj(response, output)

        with ZipFile(zip_path) as archive:
            csvs = [n for n in archive.namelist() if n.lower().endswith(".csv")]
            if not csvs:
                raise RuntimeError(f"No hay CSV dentro del ZIP: {archive.namelist()}")
            print(f"Extrayendo {csvs[0]} ...")
            with archive.open(csvs[0]) as source, dest.open("wb") as output:
                shutil.copyfileobj(source, output)

    print(f"Listo: {dest} ({dest.stat().st_size / 1e6:.1f} MB)")
    return dest


if __name__ == "__main__":
    download_dataset()
