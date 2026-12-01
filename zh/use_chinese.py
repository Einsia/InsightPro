"""Put the Chinese originals back at their normal paths, to reproduce the experiments exactly as they were run (in Chinese).

Usage (from anywhere):  python3 zh/use_chinese.py [--dry-run]
Undo (back to the English default):  git restore .   (run in the repository root)

Every file under zh/ (except this script and README.md) is the Chinese version of the file at the same relative path.
"""
import shutil
import sys
from pathlib import Path

ZH = Path(__file__).resolve().parent
ROOT = ZH.parent
dry = '--dry-run' in sys.argv
files = sorted(p for p in ZH.rglob('*') if p.is_file() and not (p.parent == ZH and p.name in ('README.md', 'use_chinese.py')))
for p in files:
    dst = ROOT / p.relative_to(ZH)
    if not dst.exists():
        sys.exit(f'{dst} does not exist; is zh/ out of date?')
    if not dry:
        shutil.copyfile(p, dst)
print(f'{len(files)} Chinese files {"would be copied" if dry else "copied"} into place. Undo with: git restore .')
