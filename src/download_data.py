"""
download_data.py — fetch the Instacart market-basket files.

Source: public Hugging Face mirror of the Instacart Online Grocery
Basket Analysis dataset (3.4M orders). ~700 MB total; only downloaded
once.

Run:  python src/download_data.py
"""
from __future__ import annotations

import pathlib
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
BASE = "https://huggingface.co/datasets/attik/Instacart-Market-Basket-Analysis/resolve/main/"
FILES = [
    "orders.csv",
    "order_products__prior.csv",
    "order_products__train.csv",
    "products.csv",
    "aisles.csv",
    "departments.csv",
]


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        target = RAW / name
        if target.exists() and target.stat().st_size > 0:
            print(f"skip {name} ({target.stat().st_size/1e6:.1f} MB)")
            continue
        print(f"downloading {name} ...", flush=True)
        urllib.request.urlretrieve(BASE + name, target)
        print(f"  done {name} ({target.stat().st_size/1e6:.1f} MB)", flush=True)
    print("all files present")


if __name__ == "__main__":
    main()
