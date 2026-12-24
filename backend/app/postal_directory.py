"""Postal existence checks using a Department of Posts CSV snapshot."""
import csv
from functools import lru_cache
from pathlib import Path
import re
import time

PIN_PATTERN = re.compile(r'[1-9][0-9]{5}')


@lru_cache(maxsize=4)
def directory_codes(path: Path, modified_ns: int, size: int) -> frozenset[str]:
    with path.open(encoding='utf-8-sig', newline='') as source:
        rows = csv.DictReader(source)
        fields = rows.fieldnames or []
        column = next((field for field in fields if field.strip().lower() == 'pincode'), None)
        if column is None:
            raise ValueError('Postal snapshot requires a pincode column')
        codes = set()
        for row in rows:
            pin = (row.get(column) or '').strip()
            if not PIN_PATTERN.fullmatch(pin):
                raise ValueError('Invalid PIN in postal snapshot')
            codes.add(pin)
        if not codes:
            raise ValueError('Empty postal snapshot')
        return frozenset(codes)


def postal_exists(pincode: str, configured_path: str, *, max_age_days: int = 90) -> bool | None:
    if not PIN_PATTERN.fullmatch(pincode):
        return False
    if not configured_path:
        return None
    path = Path(configured_path)
    stat = path.stat()
    if time.time() - stat.st_mtime > max_age_days * 86400:
        raise ValueError('Postal snapshot exceeds configured file age')
    return pincode in directory_codes(path, stat.st_mtime_ns, stat.st_size)
