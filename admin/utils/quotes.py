from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy.orm import Session

from shared.models import Quote

CENT = Decimal("0.01")


def _q(value) -> Decimal:
    return Decimal(value or 0).quantize(CENT, rounding=ROUND_HALF_UP)


def compute_totals(quote: Quote) -> dict:
    subtotal = sum((_q(i.quantity) * _q(i.unit_price) for i in quote.items if not i.is_optional), Decimal("0"))
    subtotal = _q(subtotal)
    optional_total = _q(sum((_q(i.quantity) * _q(i.unit_price) for i in quote.items if i.is_optional), Decimal("0")))
    discount = _q(subtotal * Decimal(quote.discount_percent or 0) / 100)
    base = subtotal - discount
    tax = _q(base * Decimal(quote.tax_percent or 0) / 100)
    return {"subtotal": subtotal, "discount": discount, "tax": tax, "total": _q(base + tax), "optional_total": optional_total}


def payment_base(quote: Quote) -> Decimal:
    """Monto sobre el que se calculan los hitos: precio del paquete elegido o total del presupuesto."""
    if quote.selected_package_id:
        for p in quote.packages:
            if p.id == quote.selected_package_id:
                return _q(p.price)
    return compute_totals(quote)["total"]


def milestone_amount(quote: Quote, milestone) -> Decimal:
    return _q(payment_base(quote) * Decimal(milestone.percent or 0) / 100)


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
