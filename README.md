# Medicine Supply Intelligence

Predicts medicine shortages, finds stock at risk of expiring and proposes transfers
between healthcare facilities, for a person to approve. **All data is simulated.**

## How this meets the problem statement
| Requirement | Code | Where to see it |
|---|---|---|
| Predictive stockout intelligence | `services/forecast.py`, `services/analysis.py` | Predicted stockouts |
| Medicine expiry intelligence | `services/analysis.py` | Expiry risk |
| Smart redistribution with expiry and transport limits | `services/redistribution.py` | Transfer proposals |
| Procurement planning with lead times | `services/procurement.py` | Purchase recommendations |
| Decision intelligence: why, who, what to do | `services/explain.py` | "Why?" button |
| Proposal for authorised personnel | `services/transfers.py` | Approve or Reject, history |

All thresholds are in `backend/app/config.py`.

## Features
| Feature | Method |
|---|---|
| Stockout prediction | 28-day average demand and first-expiry-first-out simulation |
| Expiry intelligence | Units each batch will leave unused at its expiry date |
| Redistribution | Most urgent shortage first; checks donor reserve, distance, transit and shelf life |
| Procurement | Covers lead time, 14-day review period and 7-day safety stock |
| Explanations | Gemini rewords computed facts; built-in text if no key or the call fails |
| Human control | Approve or reject each transfer, with a decision history |

## Demo scenario
1. Facility A has 5 units of Medicine X and uses 1.25 a day: about 4 days left.
2. Facility B has 100 units, and 10 of them are likely to expire unused.
3. The platform proposes a transfer from B to A. Press **Why?**, then **Approve**.
4. Press **Reset demo data** to replay.

## Architecture
    React (Vite)  ->  FastAPI /api  ->  services (forecast, redistribution,
                                        procurement, explain)  ->  SQLite

| Folder | Contents |
|---|---|
| `backend/app/services` | Decision logic, independent of the web layer |
| `backend/app/routes` | API endpoints |
| `backend/tests` | Unit and API tests |
| `frontend/src` | React components and API client |

## Run locally (Windows PowerShell)
Needs Python 3.12 or newer and Node.js 22 or newer.

    cd frontend
    npm install
    npm run build
    cd ../backend
    python -m venv venv
    .\venv\Scripts\Activate.ps1
    pip install -r requirements-dev.txt
    $env:DEMO_MODE="true"
    $env:GEMINI_API_KEY="your key"   # optional
    python -m uvicorn app.main:app --reload

Dashboard: http://127.0.0.1:8000  |  API docs: http://127.0.0.1:8000/docs

## Tests
`python -m unittest` and `ruff check .` in `backend`; `npm test` and `npm run lint` in `frontend`.
GitHub Actions runs all four. Frontend tests include an automated accessibility check.

## Efficiency
- Only the last 56 days of usage and the needed columns are read; usage is indexed by day.
- Binary search sizes each transfer; Gemini answers are cached.
- Responses are compressed and built assets are cached by the browser.

## Safety and accessibility
- Content Security Policy and other security headers; rate limits on AI and reset calls.
- Skip link, and a layout that adapts to small screens.
- Transfers need a named decision; the server only accepts proposals it currently makes.
- API input is validated; the Gemini key stays on the server.
- Table captions, keyboard focus outlines and a native dialog.

## Stack
React, Vite, Python, FastAPI, SQLAlchemy, SQLite, Gemini API, Docker.

## Limitations
- Forecasting is a statistical average, not a trained model; it ignores seasonality.
- Transfers use straight-line distance and move stock instantly on approval.
- No login: the approver's name is typed in and not verified.
- The demo reset is open to anyone while `DEMO_MODE=true`.
