from datetime import date
from decimal import Decimal
from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from admin.api.deps import get_db, get_current_user
from admin.schemas import (
    QUOTE_CURRENCIES, QUOTE_STATUSES,
    QuoteCreate, QuoteUpdate, QuoteResponse, QuoteListResponse,
)
from admin.utils.quote_pdf import build_quote_pdf
from admin.utils.quotes import compute_totals, milestone_amount, next_number, payment_base
from shared.models import Client, Project, Quote, QuoteItem, QuoteMilestone, QuotePackage, Transaction

FINANCE_CATEGORY = "Presupuestos"

router = APIRouter(dependencies=[Depends(get_current_user)])


def _validate(data: dict, db: Session) -> None:
    if data.get("status") is not None and data["status"] not in QUOTE_STATUSES:
        raise HTTPException(422, f"Estado inválido. Permitidos: {', '.join(QUOTE_STATUSES)}")
    if data.get("currency") is not None and data["currency"] not in QUOTE_CURRENCIES:
        raise HTTPException(422, f"Moneda inválida. Permitidas: {', '.join(QUOTE_CURRENCIES)}")
    if data.get("client_id") and not db.query(Client.id).filter(Client.id == data["client_id"]).first():
        raise HTTPException(404, "Cliente no encontrado")
    if data.get("project_id") and not db.query(Project.id).filter(Project.id == data["project_id"]).first():
        raise HTTPException(404, "Proyecto no encontrado")


def _serialize(quote: Quote) -> dict:
    return {
        **{c.name: getattr(quote, c.name) for c in Quote.__table__.columns},
        "client_name": quote.client.name if quote.client else None,
        "project_title": quote.project.title if quote.project else None,
        "items": quote.items,
        "packages": quote.packages,
        "milestones": [
            {
                "id": m.id, "position": m.position, "name": m.name, "percent": m.percent, "due_date": m.due_date,
                "amount": milestone_amount(quote, m), "paid_at": m.paid_at, "transaction_id": m.transaction_id,
            }
            for m in quote.milestones
        ],
        "payment_base": payment_base(quote),
        "totals": compute_totals(quote),
    }


def _load(db: Session, quote_id: UUID) -> Quote:
    quote = (
        db.query(Quote)
        .options(joinedload(Quote.client), joinedload(Quote.project), joinedload(Quote.items),
                 joinedload(Quote.packages), joinedload(Quote.milestones))
        .filter(Quote.id == quote_id)
        .first()
    )
    if not quote:
        raise HTTPException(404, "Presupuesto no encontrado")
    return quote


def _set_items(quote: Quote, items) -> None:
    quote.items = [
        QuoteItem(position=i, description=it.description, detail=it.detail, quantity=it.quantity,
                  unit_price=it.unit_price, is_optional=it.is_optional)
        for i, it in enumerate(items)
    ]


def _set_packages(quote: Quote, packages) -> None:
    existing = {p.id: p for p in quote.packages}
    result = []
    for i, data in enumerate(packages):
        pkg = existing.get(data.id) if data.id else None
        if pkg is None:
            pkg = QuotePackage()
        pkg.position, pkg.name, pkg.description, pkg.price = i, data.name, data.description, data.price
        result.append(pkg)
    quote.packages = result


def _set_milestones(quote: Quote, milestones) -> None:
    if milestones and sum(m.percent for m in milestones) != Decimal("100"):
        raise HTTPException(422, "Los porcentajes de los hitos de pago deben sumar 100%")
    existing = {m.id: m for m in quote.milestones}
    keep = {m.id for m in milestones if m.id}
    if any(m.transaction_id and m.id not in keep for m in quote.milestones):
        raise HTTPException(409, "No se puede quitar un hito que ya tiene cobro registrado")
    result = []
    for i, data in enumerate(milestones):
        ms = existing.get(data.id) if data.id else None
        if ms is None:
            ms = QuoteMilestone()
        ms.position, ms.name, ms.percent, ms.due_date = i, data.name, data.percent, data.due_date
        result.append(ms)
    quote.milestones = result


def _fix_selected_package(quote: Quote) -> None:
    if quote.selected_package_id and quote.selected_package_id not in {p.id for p in quote.packages}:
        quote.selected_package_id = None


@router.get("/quotes", response_model=List[QuoteListResponse])
def list_quotes(
    status: str = Query(None),
    client_id: UUID = Query(None),
    project_id: UUID = Query(None),
    limit: int = Query(200, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    query = db.query(Quote).options(joinedload(Quote.client), joinedload(Quote.items))
    if status:
        query = query.filter(Quote.status == status)
    if client_id:
        query = query.filter(Quote.client_id == client_id)
    if project_id:
        query = query.filter(Quote.project_id == project_id)
    quotes = query.order_by(Quote.created_at.desc()).offset(offset).limit(limit).all()
    return [
        {
            "id": q.id, "number": q.number, "title": q.title, "status": q.status, "currency": q.currency,
            "client_id": q.client_id, "project_id": q.project_id, "client_name": q.client.name if q.client else None,
            "issue_date": q.issue_date, "valid_until": q.valid_until,
            "total": compute_totals(q)["total"], "created_at": q.created_at,
        }
        for q in quotes
    ]


@router.get("/quotes/{quote_id}", response_model=QuoteResponse)
def get_quote(quote_id: UUID, db: Session = Depends(get_db)):
    return _serialize(_load(db, quote_id))


@router.post("/quotes", response_model=QuoteResponse, status_code=201)
def create_quote(payload: QuoteCreate, db: Session = Depends(get_db)):
    data = payload.model_dump(exclude={"items", "packages", "milestones"})
    data["selected_package_id"] = None  # el paquete se puede elegir recien cuando ya tiene id
    _validate(data, db)
    if data.get("issue_date") is None:
        data.pop("issue_date", None)

    for _ in range(3):  # reintenta si dos personas piden el mismo número a la vez
        quote = Quote(number=next_number(db), **data)
        _set_items(quote, payload.items)
        _set_packages(quote, payload.packages)
        _set_milestones(quote, payload.milestones)
        db.add(quote)
        try:
            db.commit()
            break
        except IntegrityError:
            db.rollback()
    else:
        raise HTTPException(409, "No se pudo generar el número de presupuesto, reintentá")

    return _serialize(_load(db, quote.id))


@router.patch("/quotes/{quote_id}", response_model=QuoteResponse)
def update_quote(quote_id: UUID, payload: QuoteUpdate, db: Session = Depends(get_db)):
    quote = _load(db, quote_id)
    data = payload.model_dump(exclude_unset=True, exclude={"items", "packages", "milestones"})
    _validate(data, db)
    for field, value in data.items():
        setattr(quote, field, value)
    if payload.items is not None:
        _set_items(quote, payload.items)
    if payload.packages is not None:
        _set_packages(quote, payload.packages)
    if payload.milestones is not None:
        _set_milestones(quote, payload.milestones)
    _fix_selected_package(quote)
    db.commit()
    return _serialize(_load(db, quote_id))


@router.post("/quotes/{quote_id}/duplicate", response_model=QuoteResponse, status_code=201)
def duplicate_quote(quote_id: UUID, db: Session = Depends(get_db)):
    src = _load(db, quote_id)
    copy = Quote(
        number=next_number(db), title=f"{src.title} (copia)", client_id=src.client_id, project_id=src.project_id,
        status="borrador", currency=src.currency, discount_percent=src.discount_percent, tax_percent=src.tax_percent,
        payment_terms=src.payment_terms, delivery_time=src.delivery_time, notes=src.notes,
        summary=src.summary, scope=src.scope, roles=src.roles, schedule=src.schedule,
        support_months=src.support_months, client_pays_hosting=src.client_pays_hosting,
    )
    copy.items = [
        QuoteItem(position=i.position, description=i.description, detail=i.detail, quantity=i.quantity,
                  unit_price=i.unit_price, is_optional=i.is_optional)
        for i in src.items
    ]
    copy.packages = [
        QuotePackage(position=p.position, name=p.name, description=p.description, price=p.price) for p in src.packages
    ]
    copy.milestones = [
        QuoteMilestone(position=m.position, name=m.name, percent=m.percent, due_date=m.due_date) for m in src.milestones
    ]
    db.add(copy)
    db.commit()
    return _serialize(_load(db, copy.id))


@router.delete("/quotes/{quote_id}")
def delete_quote(quote_id: UUID, db: Session = Depends(get_db)):
    quote = _load(db, quote_id)
    db.delete(quote)
    db.commit()
    return {"message": "Presupuesto eliminado exitosamente"}


@router.get("/quotes/{quote_id}/pdf")
def quote_pdf(quote_id: UUID, db: Session = Depends(get_db)):
    quote = _load(db, quote_id)
    pdf = build_quote_pdf(quote)
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{quote.number}.pdf"'},
    )


# --------------------------------------------------------- Cobros por hito -> Finanzas

def _get_milestone(quote: Quote, milestone_id: UUID) -> QuoteMilestone:
    ms = next((m for m in quote.milestones if m.id == milestone_id), None)
    if not ms:
        raise HTTPException(404, "Hito no encontrado")
    return ms


@router.post("/quotes/{quote_id}/milestones/{milestone_id}/collect", response_model=QuoteResponse)
def collect_milestone(quote_id: UUID, milestone_id: UUID, paid_on: date = Query(None), db: Session = Depends(get_db)):
    """Registra el cobro de un hito: crea el ingreso correspondiente en Finanzas."""
    quote = _load(db, quote_id)
    ms = _get_milestone(quote, milestone_id)
    if ms.transaction_id:
        raise HTTPException(409, "Este hito ya fue cobrado")
    amount = milestone_amount(quote, ms)
    if amount <= 0:
        raise HTTPException(422, "El monto del hito es cero: carga items o elegi un paquete con precio")
    paid_on = paid_on or date.today()
    tx = Transaction(
        type="ingreso", amount=amount, currency=quote.currency or "ARS", date=paid_on, category=FINANCE_CATEGORY,
        description=f"{quote.number} · {ms.name} ({Decimal(ms.percent):f}%) - {quote.title}",
    )
    db.add(tx)
    db.flush()
    ms.transaction_id, ms.paid_at = tx.id, paid_on
    db.commit()
    return _serialize(_load(db, quote_id))


@router.delete("/quotes/{quote_id}/milestones/{milestone_id}/collect", response_model=QuoteResponse)
def uncollect_milestone(quote_id: UUID, milestone_id: UUID, db: Session = Depends(get_db)):
    """Deshace el cobro: elimina el ingreso generado en Finanzas."""
    quote = _load(db, quote_id)
    ms = _get_milestone(quote, milestone_id)
    if not ms.transaction_id:
        raise HTTPException(409, "Este hito no tiene cobro registrado")
    tx = db.query(Transaction).filter(Transaction.id == ms.transaction_id).first()
    ms.transaction_id, ms.paid_at = None, None
    if tx:
        db.delete(tx)
    db.commit()
    return _serialize(_load(db, quote_id))
