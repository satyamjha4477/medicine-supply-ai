**Live Demo:** https://medicine-supply-ai.onrender.com

# Medicine Supply Intelligence

Predicts medicine shortages, flags stock at risk of expiring, proposes constrained
inter-facility transfers, and tracks supplier purchase orders for authorised hospital
staff to review and approve. **All data is simulated.**

## How this meets the problem statement
| Requirement | Code | Where to see it |
|---|---|---|
| Predictive stockout intelligence | `services/forecast.py`, `services/analysis.py` | Predicted stockouts |
| Medicine expiry intelligence | `services/analysis.py`, `services/forecast.py` | Expiry risk |
| Smart redistribution with expiry & transport limits | `services/redistribution.py` | Transfer proposals |
| Procurement planning with lead times & volatility | `services/procurement.py`, `services/transfers.py` | Purchase recommendations & Open orders |
| Decision intelligence: why, who, what to do | `services/explain.py` | "Why?" button |
| Authorised human control & audit trail | `app/auth.py`, `services/transfers.py` | Sign in, Approve/Reject, Receive, History |

All business thresholds live in `backend/app/config.py`.

## Features
| Feature | Method |
|---|---|
| Stockout prediction | Damped Holt-linear trend forecast + event-driven FEFO simulation (on-hand & in-transit) |
| Expiry intelligence | Units each batch will leave unused at its expiry date, excluding depleted lots |
| Redistribution | Urgency-first matching; tracks exact `Batch.id`, donor reserve, distance, transit, and shelf life |
| In-transit tracking | Approved transfers enter `in_transit` with `arrival_date` until marked `received` |
| Closed-loop procurement | Variance-based safety stock (`z * σ * √L`) minus open `PurchaseOrder` quantities |
| Explanations | Non-blocking `httpx` Gemini rewording with secret-free LRU cache and deterministic fallback |
| Access control | Signed HttpOnly session cookies, PBKDF2-SHA256 passwords, `viewer`/`approver`/`admin` RBAC |

## Demo scenario & accounts (`DEMO_MODE=true`)
| Username | Password | Role | Permissions |
|---|---|---|---|
| `asha` | `pharmacist123` | `approver` | Approve/reject transfers, mark received, place POs |
| `admin` | `admin123` | `admin` | All approver actions + reset demo data |
| `viewer` | `viewer123` | `viewer` | Read-only dashboard, inventory, and explanations |

1. Facility A has 5 units of Medicine X (~3–4 days of cover).
2. Facility B has 100 units, with 10 units from an expiring lot likely to go to waste.
3. Sign in as **Demo Approver** (`asha`), press **Why?**, inspect the source lots, and **Approve**.
4. Mark the in-transit delivery **Received** in Decision history, or place a supplier PO.

## Architecture
    React (Vite) -> FastAPI /api (Auth, CSRF, Per-IP Rate Limits, Typed Schemas)
                 -> services (Holt-linear forecast, FEFO, redistribution, procurement, async Gemini)
                 -> SQLite (WAL mode, foreign keys, composite indexes)

## Run locally (Windows PowerShell)
Needs Python 3.12+ and Node.js 22+.

    cd frontend
    npm install
    npm run build
    cd ../backend
    python -m venv venv
    .\venv\Scripts\Activate.ps1
    pip install -r requirements-dev.txt
    $env:DEMO_MODE="true"
    $env:SESSION_SECRET="local-dev-secret"
    $env:GEMINI_API_KEY="your key"   # optional
    python -m uvicorn app.main:app --reload

Dashboard: http://127.0.0.1:8000 | API docs (demo/dev only): http://127.0.0.1:8000/docs

## Tests & coverage gates
Backend: `ruff check .`, `coverage run --source=app -m unittest -v`, `coverage report --fail-under=90`
Frontend: `npm run lint`, `npm run test:coverage` (85%+ gate + `axe-core`), `npm run build`
GitHub Actions runs all checks on every push and pull request.

## Production configuration
- Set `DEMO_MODE=false`, a strong random `SESSION_SECRET`, `COOKIE_SECURE=true`, and `APP_USERS_JSON` with PBKDF2 hashes.
- Set `TRUST_PROXY=true` only behind a reverse proxy that overwrites `X-Forwarded-For` / `X-Forwarded-Proto`.
- `/docs` and `/redoc` are automatically disabled when `DEMO_MODE` and `ENABLE_DOCS` are unset.