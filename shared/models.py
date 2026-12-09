import uuid
from sqlalchemy import Column, String, DateTime, Boolean, Text, ForeignKey, func, Float, Enum, Numeric, Integer, Date, Time
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import declarative_base, relationship
from datetime import datetime, timezone
import enum

class ContactType(str, enum.Enum):
    PRIMARY = "PRIMARY"
    ALTERNATIVE = "ALTERNATIVE"

class SourceField(str, enum.Enum):
    FROM_MESSAGE = "FROM_MESSAGE"
    FROM_WHATSAPP_HEADER = "FROM_WHATSAPP_HEADER"
    FROM_FORM = "FROM_FORM"
    MANUAL = "MANUAL"

class ExtractionMethod(str, enum.Enum):
    REGEX = "REGEX"
    EXPLICIT_QUESTION = "EXPLICIT_QUESTION"
    USER_INPUT = "USER_INPUT"
    ADMIN_MANUAL = "ADMIN_MANUAL"

class ValidationStatus(str, enum.Enum):
    PENDING = "PENDING"
    VERIFIED = "VERIFIED"
    INVALID = "INVALID"

Base = declarative_base()

class User(Base):
    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    contact_attempts = relationship("ContactAttempt", back_populates="developer")

    def __repr__(self):
        return f"<User(email='{self.email}', is_active={self.is_active})>"

class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id = Column(String(255), unique=True, nullable=False, index=True)
    channel = Column(String(50), nullable=False)

    estado = Column(String(50), default="ABIERTA", index=True)
    proyecto_id = Column(UUID(as_uuid=True), nullable=True)

    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
    processing_started_at = Column(DateTime(timezone=True), nullable=True)

    messages = relationship("Message", back_populates="conversation", cascade="all, delete-orphan", order_by="Message.created_at")
    contacts = relationship("Contact", back_populates="conversation", cascade="all, delete-orphan")
    contact_attempts = relationship("ContactAttempt", back_populates="conversation", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Conversation(session_id='{self.session_id}', channel='{self.channel}', estado='{self.estado}')>"

class Message(Base):
    __tablename__ = "messages"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id = Column(UUID(as_uuid=True), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False)
    role = Column(String(50), nullable=False)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    processed = Column(Boolean, nullable=False, default=False)
    whatsapp_message_id = Column(String(255), nullable=True, unique=True)

    conversation = relationship("Conversation", back_populates="messages")

    def __repr__(self):
        return f"<Message(conversation_id='{self.conversation_id}', role='{self.role}')>"

class Contact(Base):
    __tablename__ = "contacts"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id = Column(UUID(as_uuid=True), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, unique=True)

    name = Column(String(255), nullable=True)
    email = Column(String(255), nullable=True, index=True)
    phone = Column(String(30), nullable=True, index=True)

    contact_type = Column(Enum(ContactType), default=ContactType.PRIMARY)
    source_field = Column(Enum(SourceField), nullable=False)
    extraction_method = Column(Enum(ExtractionMethod), nullable=False)
    validation_status = Column(Enum(ValidationStatus), default=ValidationStatus.PENDING)
    confidence_score = Column(Float, default=0.0)

    captured_by = Column(String(50), nullable=False)
    captured_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    validated_at = Column(DateTime(timezone=True), nullable=True)

    conversation = relationship("Conversation", back_populates="contacts")

    def __repr__(self):
        return f"<Contact(id='{self.id}', email='{self.email}', phone='{self.phone}', validation_status='{self.validation_status}')>"

class ContactAttempt(Base):
    __tablename__ = "contact_attempts"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id = Column(UUID(as_uuid=True), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False)
    developer_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    method = Column(String(50), nullable=False)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    conversation = relationship("Conversation", back_populates="contact_attempts")
    developer = relationship("User", back_populates="contact_attempts")

    def __repr__(self):
        return f"<ContactAttempt(developer_id='{self.developer_id}', method='{self.method}')>"

class Client(Base):
    __tablename__ = "clients"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False)
    company_name = Column(String(255), nullable=True)
    email = Column(String(255), nullable=True, index=True)
    phone = Column(String(30), nullable=True, index=True)
    status = Column(String(50), default="lead", index=True)
    notes = Column(Text, nullable=True)
    source = Column(String(50), default="manual")
    conversation_id = Column(UUID(as_uuid=True), ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    conversation = relationship("Conversation")
    projects = relationship("Project", back_populates="client")

    def __repr__(self):
        return f"<Client(name='{self.name}', email='{self.email}', status='{self.status}')>"

class Project(Base):
    __tablename__ = "projects"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title = Column(String(255), nullable=False)
    slug = Column(String(255), unique=True, nullable=False, index=True)
    short_description = Column(String(500), nullable=True)
    description = Column(Text, nullable=True)
    status = Column(String(50), default="idea", index=True)
    is_published = Column(Boolean, default=False, index=True)
    is_own_project = Column(Boolean, default=False)
    is_featured = Column(Boolean, default=False)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id", ondelete="SET NULL"), nullable=True)
    technologies = Column(String(500), nullable=True)
    category = Column(String(100), nullable=True)
    thumbnail_url = Column(String(500), nullable=True)
    demo_url = Column(String(500), nullable=True)
    repo_url = Column(String(500), nullable=True)
    result_metric = Column(String(255), nullable=True)
    display_order = Column(Float, default=0)
    started_at = Column(DateTime(timezone=True), nullable=True)
    finished_at = Column(DateTime(timezone=True), nullable=True)
    deployment_info = Column(JSONB, default=dict)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    client = relationship("Client", back_populates="projects")

    def __repr__(self):
        return f"<Project(title='{self.title}', slug='{self.slug}', status='{self.status}')>"

class PushSubscription(Base):
    """Suscripción Web Push de un dispositivo (PWA) del admin."""
    __tablename__ = "push_subscriptions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    endpoint = Column(Text, nullable=False, unique=True)
    p256dh = Column(String(255), nullable=False)
    auth = Column(String(255), nullable=False)
    user_agent = Column(String(500), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    def __repr__(self):
        return f"<PushSubscription(user_id='{self.user_id}')>"


class Quote(Base):
    """Presupuesto emitido a un cliente."""
    __tablename__ = "quotes"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    number = Column(String(30), unique=True, nullable=False, index=True)  # PRES-2026-001
    title = Column(String(255), nullable=False)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id", ondelete="SET NULL"), nullable=True, index=True)
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True)
    status = Column(String(30), default="borrador", index=True)  # borrador|enviado|aprobado|rechazado|vencido
    currency = Column(String(3), default="ARS")
    issue_date = Column(Date, default=lambda: datetime.now(timezone.utc).date())
    valid_until = Column(Date, nullable=True)
    discount_percent = Column(Numeric(5, 2), default=0)
    tax_percent = Column(Numeric(5, 2), default=0)  # IVA (0 o 21)
    payment_terms = Column(Text, nullable=True)     # ej: 50% anticipo, 50% contra entrega
    delivery_time = Column(String(255), nullable=True)  # ej: 30 días hábiles
    notes = Column(Text, nullable=True)             # observaciones visibles en el PDF
    internal_notes = Column(Text, nullable=True)    # solo admin, no va al PDF
    # Secciones de texto libre de la propuesta (todas opcionales)
    summary = Column(Text, nullable=True)           # resumen ejecutivo
    scope = Column(Text, nullable=True)             # alcance / soluciones clave
    roles = Column(Text, nullable=True)             # experiencia por roles
    schedule = Column(Text, nullable=True)          # plan de trabajo / cronograma
    support_months = Column(Integer, nullable=True)  # meses de soporte incluidos
    client_pays_hosting = Column(Boolean, nullable=False, default=False, server_default="false")  # hosting y dominio a cargo del cliente
    selected_package_id = Column(UUID(as_uuid=True), nullable=True)  # paquete elegido: base de los cobros por hitos
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    client = relationship("Client")
    project = relationship("Project")
    items = relationship(
        "QuoteItem", back_populates="quote", cascade="all, delete-orphan", order_by="QuoteItem.position"
    )
    packages = relationship(
        "QuotePackage", back_populates="quote", cascade="all, delete-orphan", order_by="QuotePackage.position"
    )
    milestones = relationship(
        "QuoteMilestone", back_populates="quote", cascade="all, delete-orphan", order_by="QuoteMilestone.position"
    )

    def __repr__(self):
        return f"<Quote(number='{self.number}', status='{self.status}')>"


class QuoteItem(Base):
    __tablename__ = "quote_items"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    quote_id = Column(UUID(as_uuid=True), ForeignKey("quotes.id", ondelete="CASCADE"), nullable=False, index=True)
    position = Column(Integer, default=0)
    description = Column(String(500), nullable=False)
    detail = Column(Text, nullable=True)
    quantity = Column(Numeric(10, 2), default=1)
    unit_price = Column(Numeric(14, 2), default=0)
    is_optional = Column(Boolean, nullable=False, default=False, server_default="false")  # opcional: no suma al total

    quote = relationship("Quote", back_populates="items")


class QuotePackage(Base):
    """Paquete alternativo de un presupuesto (ej: base $450.000 vs. con módulos $600.000)."""
    __tablename__ = "quote_packages"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    quote_id = Column(UUID(as_uuid=True), ForeignKey("quotes.id", ondelete="CASCADE"), nullable=False, index=True)
    position = Column(Integer, default=0)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    price = Column(Numeric(14, 2), default=0)

    quote = relationship("Quote", back_populates="packages")


class QuoteMilestone(Base):
    """Hito de pago (ej: 30/40/30). Al cobrarse genera un ingreso en Finanzas."""
    __tablename__ = "quote_milestones"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    quote_id = Column(UUID(as_uuid=True), ForeignKey("quotes.id", ondelete="CASCADE"), nullable=False, index=True)
    position = Column(Integer, default=0)
    name = Column(String(255), nullable=False)
    percent = Column(Numeric(5, 2), nullable=False)
    due_date = Column(Date, nullable=True)
    transaction_id = Column(UUID(as_uuid=True), ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True)
    paid_at = Column(Date, nullable=True)

    quote = relationship("Quote", back_populates="milestones")
    transaction = relationship("Transaction")


class Task(Base):
    """Tarea del tablero / calendario, ligada opcionalmente a un proyecto y/o cliente."""
    __tablename__ = "tasks"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    status = Column(String(20), default="todo", index=True)      # todo|doing|done
    priority = Column(String(20), default="media")               # alta|media|baja
    due_date = Column(Date, nullable=True, index=True)
    start_time = Column(Time, nullable=True)                     # hora de inicio (vista semanal)
    duration_minutes = Column(Integer, nullable=True)            # duración; por defecto 60 si hay hora
    position = Column(Float, default=0)                          # orden dentro de la columna
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id", ondelete="SET NULL"), nullable=True, index=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    def __repr__(self):
        return f"<Task(title='{self.title}', status='{self.status}')>"


class Transaction(Base):
    """Movimiento contable de la empresa: ingreso o gasto."""
    __tablename__ = "transactions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    type = Column(String(10), nullable=False, index=True)        # ingreso|gasto
    amount = Column(Numeric(14, 2), nullable=False)
    currency = Column(String(3), nullable=False, default="ARS")  # ARS|USD
    date = Column(Date, nullable=False, index=True)
    category = Column(String(100), nullable=True)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    def __repr__(self):
        return f"<Transaction(type='{self.type}', amount='{self.amount}')>"
