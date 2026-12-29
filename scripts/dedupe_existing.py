#!/usr/bin/env python3
"""Fusiona duplicados (archivo + fila del CV). Uso: python scripts/dedupe_existing.py [--root .] [--apply]"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from certfolio.dedupe import run  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--root", default=".")
ap.add_argument("--apply", action="store_true")
a = ap.parse_args()
pairs = run(a.root, a.apply)
for keep, dup, title in pairs:
    print(f"{'fusionado' if a.apply else 'fusionaría'}: {dup} -> {keep}  {title}")
print(f"{len(pairs)} par(es)" + ("" if a.apply else "  (dry-run; usa --apply)"))
