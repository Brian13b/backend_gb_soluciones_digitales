# GB Soluciones Digitales - Backend (Bot & Admin Panel)

Solución empresarial de **atención automatizada y gestión de leads** para GB Soluciones Digitales. Sistema de dos servicios independientes (Bot y Admin) compartiendo una base de datos PostgreSQL, desplegado en Railway con integración de WhatsApp Cloud API y un LLM en Groq (`openai/gpt-oss-120b`).

## 🎯 Descripción General

- **Bot Service:** Asistente GiBi para WhatsApp y la web: responde consultas sobre los servicios y capta el contacto del interesado.
- **Admin Service:** API protegida con JWT que alimenta el panel de administración (PWA): conversaciones y leads, clientes, proyectos, presupuestos (con PDF), tareas, finanzas (ingresos y gastos) y notificaciones push.
- **Base de Datos Compartida:** PostgreSQL con modelos para Conversation, Message, Contact, ContactAttempt, User, Client, Project, Quote, Task, Transaction y suscripciones push. Las tablas se crean al arrancar.
- **Despliegue:** Railway redespliega al hacer push a `main`; GitHub Actions corre los tests en cada push.

---

## 📋 Requisitos

- **Python:** 3.13+
- **Base de Datos:** PostgreSQL 15+
- **Entorno:** Railway (producción) / Local con .env

### Dependencias Principales

Ver `requirements.txt` para lista completa. Principales:

```
fastapi>=0.110.0            # Framework web asíncrono
uvicorn[standard]>=0.28.0   # Servidor ASGI
sqlalchemy>=2.0.0,<2.1.0    # ORM para base de datos
psycopg2-binary>=2.9.9      # Driver PostgreSQL
pydantic>=2.7.0             # Validación de datos
openai>=1.58.0              # Cliente para APIs compatibles con OpenAI
PyJWT>=2.10.0               # Tokens JWT para autenticación
pywebpush>=2.0.0            # Notificaciones push (PWA)
reportlab>=4.0.0            # PDF de presupuestos
```

---

## 📂 Estructura del Proyecto

```
backend_gb_soluciones_digitales/
├── .github/
│   └── workflows/
│       └── main.yml                 # CI/CD Pipeline (GitHub Actions)
├── bot/                             # Bot Service
│   ├── __init__.py
│   ├── main.py                      # FastAPI
│   ├── api/
│   │   ├── __init__.py
│   │   └── routes.py                # chatweb y webhook de whatsapp
│   ├── core/
│   │   ├── config.py                # Variables de entorno
│   │   ├── limites.py               # Límite de mensajes web por IP
│   │   └── security.py              # Firma del webhook
│   ├── bot_logic.py                 # Integracion con el LLM y logica de ruteo
│   ├── crud.py                      # Database
│   ├── database.py                  # SQLAlchemy
│   ├── models.py                    # ORM 
│   ├── schemas.py                   
│   ├── SYSTEM_PROMPT.md             # Prompt del bot
│   └── services/
│       ├── __init__.py
│       ├── data_servicios.json      # Catalogo de servicios
│       └── servicio_manager.py      # logica de servicio
├── admin/                           # Admin
│   ├── __init__.py
│   ├── main.py                      # FastAPI
│   ├── api/
│   │   ├── __init__.py
│   │   ├── deps.py                  # JWT authentication
│   │   └── routes/
│   │       ├── __init__.py
│   │       ├── auth.py              
│   │       ├── conversations.py     
│   │       ├── contact_attempts.py  
│   │       ├── clients.py           
│   │       ├── projects.py          
│   │       ├── quotes.py            # Presupuestos (+ PDF)
│   │       ├── tasks.py             # Tablero y calendario
│   │       ├── transactions.py      # Finanzas: ingresos y gastos
│   │       ├── push.py              # Notificaciones push
│   │       └── stats.py             
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py                
│   │   └── security.py              
│   ├── database.py                  # SQLAlchemy
│   ├── models.py                    
│   ├── schemas.py                   
│   ├── scripts/
│   │   ├── create_admin.py          # Crear usuario admin
│   │   └── generate_vapid.py        # Generar claves VAPID para push
│   └── utils/
│       ├── __init__.py
│       ├── helpers.py
│       ├── quotes.py                # Numeración y totales de presupuestos
│       └── quote_pdf.py             # Generación del PDF
├── shared/                          # Código común a bot y admin
│   ├── __init__.py
│   ├── models.py                    # Modelos ORM (SQLAlchemy)
│   ├── schemas.py                   # Schemas unificados
│   └── push.py                      # Envío de notificaciones push
├── tests/                           # Tests del bot y evaluación del modelo
├── .env                             
├── .env.example                     
├── .gitignore
├── Procfile                         # Comando deploy Railway
├── requirements.txt                 
└── README.md                        
```

---

## 🏗️ Arquitectura

### Flujo de Datos

```
┌──────────────────────────────────────────────────────┐
│                   CLIENTE                            │
├──────────────────────────────────────────────────────┤
│     WhatsApp (via Meta Cloud API) OR Web Widget      │
└──────────────────────┬───────────────────────────────┘
                       │
                       ↓
        ┌──────────────────────────────────┐
        │          BOT SERVICE             │
        ├──────────────────────────────────┤
        │ POST /api/webhook   ← WhatsApp   │
        │ POST /api/chat-web  ← Web        │
        │ GET /health         ← Monitoring │
        └──────────────┬───────────────────┘
                       │
                       ↓
        ┌──────────────────────────────────┐
        │  LLM (Groq)                     │
        └──────────────┬───────────────────┘
                       │
                       ↓
        ┌──────────────────────────────────┐
        │    PostgreSQL Database           │
        └──────────────┬───────────────────┘
                       │
        ┌──────────────┴───────────────────┐
        │                                  │
        ↓                                  ↓
   ┌─────────────────────┐      ┌───────────────────────────────┐
   │ ADMIN               │      │ CLIENTE (WhatsApp)            │
   └─────────────────────┘      │ Obtiene respuesta de la IA    │
                                └───────────────────────────────┘
```

---

## 🚀 Instalación y Ejecución

### Local

```bash
# 1. Clonar repositorio
git clone https://github.com/Brian13b/backend_gb_soluciones_digitales.git
cd backend_gb_soluciones_digitales

# 2. Crear entorno virtual
python -m venv .venv

# 3. Activar entorno
# En Windows:
.venv\Scripts\activate
# En macOS/Linux:
source .venv/bin/activate

# 4. Instalar dependencias
pip install -r requirements.txt

# 5. Crear archivo .env
cp .env.example .env
# Editar .env con credenciales reales
```

### Variables de entorno

| Variable | Servicio | Descripción |
|----------|----------|-------------|
| `DATABASE_URL` | ambos | Conexión a PostgreSQL |
| `SECRET_KEY` | admin | Clave para firmar los JWT (obligatoria, el admin no arranca sin ella) |
| `API_ENV`, `LOG_LEVEL` | admin | Entorno y nivel de logs |
| `EXTRA_CORS_ORIGINS` | admin | Orígenes CORS adicionales, separados por coma |
| `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT` | admin | Claves para notificaciones push. Se generan con `python -m admin.scripts.generate_vapid` |
| `WHATSAPP_TOKEN`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_APP_SECRET` | bot | Credenciales de WhatsApp Cloud API |
| `LLM_API_KEY`, `BOT_NAME` | bot | Clave del LLM (Groq) y nombre del bot |
| `LLM_BASE_URL`, `LLM_MODEL`, `LLM_REASONING_EFFORT` | bot | Opcionales, para cambiar de proveedor o modelo |

### Crear el usuario admin

```bash
python -m admin.scripts.create_admin
```

### Ejecutar Servicios Localmente

#### **Bot Service**
```bash
# Terminal 1
uvicorn bot.main:app --reload --host 0.0.0.0 --port 8000

curl http://localhost:8000/health
# Response: {"status": "ok"}
```

#### **Admin Service**
```bash
# Terminal 2
uvicorn admin.main:app --reload --host 0.0.0.0 --port 8001

curl http://localhost:8001/health
# Response: {"status": "ok"}
```

#### **Test Chat Endpoint**
```bash
# Terminal 3
curl -X POST http://localhost:8000/api/chat-web \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "3f0c9a52-6d1e-4b7a-9c3d-2a8f5e1b7c40",
    "mensaje": "Hola, necesito una app web"
  }'
```

### Tests

```bash
pip install pytest
python -m pytest tests          # sin red ni claves reales: LLM y Meta simulados
python tests/probar_modelo.py   # 3 mensajes contra el modelo real (usa la clave del .env)
python tests/evaluar_modelo.py  # casos difíciles, para revisar a ojo antes de cambiar prompt o modelo
```

---

## 🚢 Despliegue en Railway

### Deploy Automático

1. Push a `main` en GitHub
2. GitHub Actions revisa la sintaxis y corre los tests
3. Railway detecta cambios y redespliega. Para que espere a que pasen los tests, activar "Wait for CI" en el servicio
4. Health check en `GET /health` valida startup
---

## 📡 Endpoints Disponibles

### Bot

| Método | Endpoint | Descripción |
|--------|----------|-------------|
| `GET` | `/health` | Health check (usado por Railway) |
| `POST` | `/api/chat-web` | Chat desde widget web |
| `POST` | `/api/webhook` | Webhook de WhatsApp Cloud API |
| `GET` | `/api/webhook` | Verificación de webhook (Meta) |

### Admin

Todas las rutas de `/api` exigen JWT (`Authorization: Bearer <token>`), salvo el login y `/health`.

| Método | Endpoint | Descripción |
|--------|----------|-------------|
| `POST` | `/api/auth/login` | Obtener JWT (sin auth) |
| `GET` | `/api/auth/me` | Usuario actual |
| `GET` | `/api/conversations` | Listar conversaciones |
| `GET` / `DELETE` | `/api/conversations/{id}` | Detalle / eliminar |
| `PATCH` | `/api/conversations/{id}/estado` | Cambiar estado |
| `POST` | `/api/conversations/{id}/convert-to-client` | Convertir lead en cliente |
| `GET` / `POST` | `/api/conversations/{id}/contact-attempt(s)` | Historial / registrar intento de contacto |
| `GET` | `/api/stats` | Analytics |
| `GET` / `POST` | `/api/clients` | Listar / crear clientes |
| `GET` / `PATCH` / `DELETE` | `/api/clients/{id}` | Detalle / editar / eliminar |
| `GET` / `POST` | `/api/projects` | Listar / crear proyectos |
| `GET` / `PATCH` / `DELETE` | `/api/projects/{id}` | Detalle / editar / eliminar |
| `GET` / `POST` | `/api/quotes` | Listar / crear presupuestos |
| `GET` / `PATCH` / `DELETE` | `/api/quotes/{id}` | Detalle / editar / eliminar |
| `POST` | `/api/quotes/{id}/duplicate` | Duplicar presupuesto |
| `GET` | `/api/quotes/{id}/pdf` | Descargar PDF |
| `GET` / `POST` | `/api/tasks` | Listar (filtros: `status`, `project_id`, `client_id`, `due_from`, `due_to`) / crear tareas |
| `PATCH` / `DELETE` | `/api/tasks/{id}` | Editar / eliminar |
| `GET` / `POST` | `/api/transactions` | Listar (filtros: `type`, `currency`, `date_from`, `date_to`) / crear movimientos |
| `GET` / `PATCH` / `DELETE` | `/api/transactions/{id}` | Detalle / editar / eliminar |
| `GET` | `/api/push/public-key` | Clave pública VAPID |
| `POST` | `/api/push/subscribe`, `/unsubscribe`, `/test` | Suscripción y prueba de notificaciones |
| `GET` | `/health` | Health check (sin auth) |

#### Finanzas (`/api/transactions`)

Cada movimiento tiene: `type` (`ingreso` o `gasto`), `amount` (mayor a 0), `currency` (`ARS` o `USD`), `date` (`YYYY-MM-DD`), `category` y `description` opcionales. Los totales se calculan en el frontend y nunca se mezclan monedas.

```bash
curl -X POST http://localhost:8001/api/transactions   -H "Authorization: Bearer <token>" -H "Content-Type: application/json"   -d '{"type": "ingreso", "amount": 150000, "currency": "ARS", "date": "2026-11-30", "category": "Proyecto"}'
```

### Límites del bot

- Mensajes de hasta 1.500 caracteres.
- Web: 6 mensajes por minuto y 60 por día por IP. Además, 20 cada 3 minutos por conversación en ambos canales.
- WhatsApp: solo texto; a audios, imágenes y otros formatos responde que no puede leerlos.
- El plan gratuito de Groq permite 8.000 tokens por minuto, compartidos entre todos los clientes.

---

## 🔐 Seguridad

- ✅ Credenciales en `.env` (no en código)
- ✅ JWT tokens con expiración
- ✅ Todas las rutas del admin exigen autenticación
- ✅ CORS configurado para dominios específicos
- ✅ Password hashing con bcrypt
- ✅ Variables de entorno cifradas en Railway
- ✅ Límite de intentos en el login y de mensajes en el chat web; firma obligatoria en el webhook
- ✅ Logs del bot sin teléfonos ni contenido de mensajes
- ⚠️ **TODO:** Pasar una conversación a una persona y pausar el bot
- ⚠️ **TODO:** HTTPS enforcement

---

## 📄 Licencia

Propietario de **GB Soluciones Digitales**. Uso interno únicamente.
