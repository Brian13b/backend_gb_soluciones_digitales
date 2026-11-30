from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy.orm import Session

from shared.models import Quote

CENT = Decimal("0.01")


def _q(value) -> Decimal:
    return Decimal(value or 0).quantize(CENT, rounding=ROUND_HALF_UP)


def compute_totals(quote: Quote) -> dict:
    subtotal = sum((_q(i.quantity) * _q(i.unit_price) for i in quote.items), Decimal("0"))
    subtotal = _q(subtotal)
    discount = _q(subtotal * Decimal(quote.discount_percent or 0) / 100)
    base = subtotal - discount
    tax = _q(base * Decimal(quote.tax_percent or 0) / 100)
    return {"subtotal": subtotal, "discount": discount, "tax": tax, "total": _q(base + tax)}


def next_number(db: Session, year: int | None = None) -> str:
    year = year or date.today().year
    prefix = f"PRES-{year}-"
    existing = db.query(Quote.number).filter(Quote.number.like(f"{prefix}%")).all()
    last = 0
    for (num,) in existing:
        try:
            last = max(last, int(num.rsplit("-", 1)[1]))
        except (ValueError, IndexError):
            continue
    return f"{prefix}{last + 1:03d}"
