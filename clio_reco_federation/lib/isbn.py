"""ISBN-10 och ISBN-13 för samma utgåva. Ren Python."""
from __future__ import annotations

import re


def _check_10(digits: str) -> str:
    total = sum((10 - position) * int(digit) for position, digit in enumerate(digits))
    check = (11 - total % 11) % 11
    return 'X' if check == 10 else str(check)


def _check_13(digits: str) -> str:
    total = sum(int(digit) * (3 if position % 2 else 1) for position, digit in enumerate(digits))
    return str((10 - total % 10) % 10)


def to_isbn13(value: str) -> str | None:
    """Giltigt ISBN-10 eller ISBN-13 → ISBN-13. Fel längd eller kontrollsiffra → None."""
    text = re.sub(r'[\s\-]', '', str(value or '')).upper()
    if re.fullmatch(r'97[89]\d{10}', text):
        return text if _check_13(text[:12]) == text[12] else None
    if re.fullmatch(r'\d{9}[\dX]', text) and _check_10(text[:9]) == text[9]:
        return '978' + text[:9] + _check_13('978' + text[:9])
    return None


def variants(value: str) -> set[str]:
    """Skrivsätten som samma utgåva kan vara lagrad under."""
    isbn13 = to_isbn13(value)
    if not isbn13:
        return set()
    found = {isbn13}
    if isbn13.startswith('978'):
        check = _check_10(isbn13[3:12])
        found |= {isbn13[3:12] + check, isbn13[3:12] + check.lower()}
    return found
