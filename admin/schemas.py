from pydantic import BaseModel, Field
from typing import List, Optional
from uuid import UUID
from datetime import datetime, time

from shared.schemas import (

    LoginRequest,
    TokenResponse,
    RefreshTokenRequest,

    UserCreate,
    UserResponse,

    MessageCreate,
    MessageSchema,

    ConversationListSchema,
    ConversationDetailSchema,
    ConversationSchema,

    ContactAttemptCreate,
    ContactAttemptSchema,

    ChatWebRequest,
    ChatResponse,
    WhatsAppMessage,
    WhatsAppPayload,
)

class ClientCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    company_name: Optional[str] = Field(None, max_length=255)
    email: Optional[str] = Field(None, max_length=255)
    phone: Optional[str] = Field(None, max_length=30)
    status: str = Field(default="lead", max_length=50)
    notes: Optional[str] = None
    source: str = Field(default="manual", max_length=50)
    conversation_id: Optional[UUID] = None

class ClientUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    company_name: Optional[str] = Field(None, max_length=255)
    email: Optional[str] = Field(None, max_length=255)
    phone: Optional[str] = Field(None, max_length=30)
    status: Optional[str] = Field(None, max_length=50)
    notes: Optional[str] = None
    source: Optional[str] = Field(None, max_length=50)

class ClientResponse(BaseModel):
    id: UUID
    name: str
    company_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    status: str
    notes: Optional[str] = None
    source: str
    conversation_id: Optional[UUID] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class ClientListResponse(BaseModel):
    id: UUID
    name: str
    company_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    status: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class ProjectCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    slug: str = Field(..., min_length=1, max_length=255)
    short_description: Optional[str] = Field(None, max_length=500)
    description: Optional[str] = None
    status: str = Field(default="idea", max_length=50)
    is_published: bool = False
    is_own_project: bool = False
    is_featured: bool = False
    client_id: Optional[UUID] = None
    technologies: Optional[str] = Field(None, max_length=500)
    category: Optional[str] = Field(None, max_length=100)
    thumbnail_url: Optional[str] = Field(None, max_length=500)
    demo_url: Optional[str] = Field(None, max_length=500)
    repo_url: Optional[str] = Field(None, max_length=500)
    result_metric: Optional[str] = Field(None, max_length=255)
    display_order: float = 0
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    deployment_info: Optional[dict] = {}

class ProjectUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=255)
    slug: Optional[str] = Field(None, min_length=1, max_length=255)
    short_description: Optional[str] = Field(None, max_length=500)
    description: Optional[str] = None
    status: Optional[str] = Field(None, max_length=50)
    is_published: Optional[bool] = None
    is_own_project: Optional[bool] = None
    is_featured: Optional[bool] = None
    client_id: Optional[UUID] = None
    technologies: Optional[str] = Field(None, max_length=500)
    category: Optional[str] = Field(None, max_length=100)
    thumbnail_url: Optional[str] = Field(None, max_length=500)
    demo_url: Optional[str] = Field(None, max_length=500)
    repo_url: Optional[str] = Field(None, max_length=500)
    result_metric: Optional[str] = Field(None, max_length=255)
    display_order: Optional[float] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    deployment_info: Optional[dict] = None

class ProjectResponse(BaseModel):
    id: UUID
    title: str
    slug: str
    short_description: Optional[str] = None
    description: Optional[str] = None
    status: str
    is_published: bool
    is_own_project: bool
    is_featured: bool
    client_id: Optional[UUID] = None
    technologies: Optional[str] = None
    category: Optional[str] = None
    thumbnail_url: Optional[str] = None
    demo_url: Optional[str] = None
    repo_url: Optional[str] = None
    result_metric: Optional[str] = None
    display_order: float
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    deployment_info: Optional[dict] = None  
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class ProjectListResponse(BaseModel):
    id: UUID
    title: str
    slug: str
    short_description: Optional[str] = None
    status: str
    is_published: bool
    is_featured: bool
    client_id: Optional[UUID] = None
    category: Optional[str] = None
    thumbnail_url: Optional[str] = None
    display_order: float
    created_at: datetime

    class Config:
        from_attributes = True

__all__ = [
    "LoginRequest",
    "TokenResponse",
    "RefreshTokenRequest",

    "UserCreate",
    "UserResponse",

    "MessageCreate",
    "MessageSchema",

    "ConversationListSchema",
    "ConversationDetailSchema",
    "ConversationSchema",

    "ContactAttemptCreate",
    "ContactAttemptSchema",

    "ChatWebRequest",
    "ChatResponse",
    "WhatsAppMessage",
    "WhatsAppPayload",

    "ClientCreate",
    "ClientUpdate",
    "ClientResponse",
    "ClientListResponse",

    "ProjectCreate",
    "ProjectUpdate",
    "ProjectResponse",
    "ProjectListResponse",
]


# ---------------------------------------------------------------- Presupuestos
from datetime import date, date as date_type
from decimal import Decimal

QUOTE_STATUSES = ("borrador", "enviado", "aprobado", "rechazado", "vencido")
QUOTE_CURRENCIES = ("ARS", "USD")


class QuoteItemIn(BaseModel):
    description: str = Field(..., min_length=1, max_length=500)
    detail: Optional[str] = None
    quantity: Decimal = Field(default=Decimal("1"), gt=0, max_digits=10, decimal_places=2)
    unit_price: Decimal = Field(default=Decimal("0"), ge=0, max_digits=14, decimal_places=2)
    is_optional: bool = False  # opcional: se muestra aparte y no suma al total


class QuoteItemOut(QuoteItemIn):
    id: UUID
    position: int

    class Config:
        from_attributes = True


class QuotePackageIn(BaseModel):
    id: Optional[UUID] = None
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    price: Decimal = Field(default=Decimal("0"), ge=0, max_digits=14, decimal_places=2)


class QuotePackageOut(QuotePackageIn):
    id: UUID
    position: int

    class Config:
        from_attributes = True


class QuoteMilestoneIn(BaseModel):
    id: Optional[UUID] = None  # si viene, conserva el cobro ya registrado
    name: str = Field(..., min_length=1, max_length=255)
    percent: Decimal = Field(..., gt=0, le=100, max_digits=5, decimal_places=2)
    due_date: Optional[date] = None


class QuoteMilestoneOut(QuoteMilestoneIn):
    id: UUID
    position: int
    amount: Decimal = Decimal("0")
    paid_at: Optional[date] = None
    transaction_id: Optional[UUID] = None


class QuoteBase(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    client_id: Optional[UUID] = None
    project_id: Optional[UUID] = None
    status: str = "borrador"
    currency: str = "ARS"
    issue_date: Optional[date] = None
    valid_until: Optional[date] = None
    discount_percent: Decimal = Field(default=Decimal("0"), ge=0, le=100)
    tax_percent: Decimal = Field(default=Decimal("0"), ge=0, le=100)
    payment_terms: Optional[str] = None
    delivery_time: Optional[str] = Field(None, max_length=255)
    notes: Optional[str] = None
    internal_notes: Optional[str] = None
    summary: Optional[str] = None
    scope: Optional[str] = None
    roles: Optional[str] = None
    schedule: Optional[str] = None
    support_months: Optional[int] = Field(None, ge=0, le=120)
    client_pays_hosting: bool = False
    selected_package_id: Optional[UUID] = None


class QuoteCreate(QuoteBase):
    items: List[QuoteItemIn] = []
    packages: List[QuotePackageIn] = []
    milestones: List[QuoteMilestoneIn] = []


class QuoteUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=255)
    client_id: Optional[UUID] = None
    project_id: Optional[UUID] = None
    status: Optional[str] = None
    currency: Optional[str] = None
    issue_date: Optional[date] = None
    valid_until: Optional[date] = None
    discount_percent: Optional[Decimal] = Field(None, ge=0, le=100)
    tax_percent: Optional[Decimal] = Field(None, ge=0, le=100)
    payment_terms: Optional[str] = None
    delivery_time: Optional[str] = Field(None, max_length=255)
    notes: Optional[str] = None
    internal_notes: Optional[str] = None
    summary: Optional[str] = None
    scope: Optional[str] = None
    roles: Optional[str] = None
    schedule: Optional[str] = None
    support_months: Optional[int] = Field(None, ge=0, le=120)
    client_pays_hosting: Optional[bool] = None
    selected_package_id: Optional[UUID] = None
    items: Optional[List[QuoteItemIn]] = None  # si viene, reemplaza todos los ítems
    packages: Optional[List[QuotePackageIn]] = None
    milestones: Optional[List[QuoteMilestoneIn]] = None


class QuoteTotals(BaseModel):
    subtotal: Decimal
    discount: Decimal
    tax: Decimal
    total: Decimal
    optional_total: Decimal = Decimal("0")  # suma de ítems opcionales (no incluida en total)


class QuoteResponse(QuoteBase):
    id: UUID
    number: str
    client_name: Optional[str] = None
    project_title: Optional[str] = None
    items: List[QuoteItemOut] = []
    packages: List[QuotePackageOut] = []
    milestones: List[QuoteMilestoneOut] = []
    payment_base: Decimal = Decimal("0")  # monto sobre el que se calculan los hitos
    totals: QuoteTotals
    created_at: datetime
    updated_at: datetime


class QuoteListResponse(BaseModel):
    id: UUID
    number: str
    title: str
    status: str
    currency: str
    client_id: Optional[UUID] = None
    project_id: Optional[UUID] = None
    client_name: Optional[str] = None
    issue_date: Optional[date] = None
    valid_until: Optional[date] = None
    total: Decimal
    created_at: datetime


# ── Tareas ────────────────────────────────────────────────────────────────

TASK_STATUSES = ("todo", "doing", "done")
TASK_PRIORITIES = ("alta", "media", "baja")


class TaskCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    status: str = Field(default="todo", pattern="^(todo|doing|done)$")
    priority: str = Field(default="media", pattern="^(alta|media|baja)$")
    due_date: Optional[date] = None
    start_time: Optional[time] = None
    duration_minutes: Optional[int] = Field(None, ge=5, le=1440)
    position: Optional[float] = None
    project_id: Optional[UUID] = None
    client_id: Optional[UUID] = None


class TaskUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    status: Optional[str] = Field(None, pattern="^(todo|doing|done)$")
    priority: Optional[str] = Field(None, pattern="^(alta|media|baja)$")
    due_date: Optional[date] = None
    start_time: Optional[time] = None
    duration_minutes: Optional[int] = Field(None, ge=5, le=1440)
    position: Optional[float] = None
    project_id: Optional[UUID] = None
    client_id: Optional[UUID] = None


class TaskResponse(BaseModel):
    id: UUID
    title: str
    description: Optional[str] = None
    status: str
    priority: str
    due_date: Optional[date] = None
    start_time: Optional[time] = None
    duration_minutes: Optional[int] = None
    position: float
    project_id: Optional[UUID] = None
    client_id: Optional[UUID] = None
    completed_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class TransactionCreate(BaseModel):
    type: str = Field(..., pattern="^(ingreso|gasto)$")
    amount: Decimal = Field(..., gt=0, max_digits=14, decimal_places=2)
    currency: str = Field(default="ARS", pattern="^(ARS|USD)$")
    date: date_type
    category: Optional[str] = Field(None, max_length=100)
    description: Optional[str] = None


class TransactionUpdate(BaseModel):
    type: Optional[str] = Field(None, pattern="^(ingreso|gasto)$")
    amount: Optional[Decimal] = Field(None, gt=0, max_digits=14, decimal_places=2)
    currency: Optional[str] = Field(None, pattern="^(ARS|USD)$")
    date: Optional[date_type] = None
    category: Optional[str] = Field(None, max_length=100)
    description: Optional[str] = None


class TransactionResponse(BaseModel):
    id: UUID
    type: str
    amount: Decimal
    currency: str
    date: date_type
    category: Optional[str] = None
    description: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
