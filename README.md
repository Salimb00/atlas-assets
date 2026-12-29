# Atlas Assets

[![CI](https://github.com/Salimb00/atlas-assets/actions/workflows/ci.yml/badge.svg)](https://github.com/Salimb00/atlas-assets/actions/workflows/ci.yml)

A full-stack IT asset management portfolio project. Atlas tracks organizational hardware, its assignment, location and lifecycle, with a role-based workspace and a change log for registrations, edits and removals.

## Features
- Dashboard, search, category/status filters, sorting and pagination
- Create, update and remove asset records; unique asset tags and serial numbers
- Administrator and read-only viewer roles, enforced by the API
- Local sign-in, server-side sessions, salted password hashes and explicit logout
- Persistent SQLite inventory with transactional, actor-aware activity logging
- CSV export of the filtered inventory (formula injection precautions)
- Responsive interface and interactive OpenAPI documentation

## Run the application locally

Requirements: Python 3.11+ (tested with Python 3.12) and a browser. Node.js is only needed for JavaScript tests.

**Windows:** double-click `Start Atlas.bat`. Or use PowerShell in the extracted project directory:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:ATLAS_DEMO="1"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**macOS/Linux:**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
ATLAS_DEMO=1 .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). Use **Try administrator** or **Try read-only viewer** to explore the fictional inventory.

| Demo account | Password | Permissions |
| --- | --- | --- |
| demo-admin | AtlasDemoAdmin!2026 | Read, create, update, delete, export |
| demo-viewer | AtlasDemoViewer!2026 | Read and export |

These intentionally public sample credentials are enabled only by `ATLAS_DEMO=1`. The demo uses a separate database at `data/atlas-demo.sqlite3`, initialized with 12 fictional records. Do not expose demo mode publicly or put real employee information into it.

To run without demo accounts, omit/unset `ATLAS_DEMO`, then provision an account before starting the server:

```bash
python -m app.users my-admin --name "IT Administrator" --role admin
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The account CLI prompts for the password without echoing it. Use `--role viewer` for read-only accounts. Non-demo mode uses `data/atlas.sqlite3`. Set `ATLAS_DB` to an alternative database file. Set `ATLAS_SECURE_COOKIES=1` when serving over HTTPS.

### Offline preview

Open `Atlas Assets preview.html` in a browser to explore the same interface directly. This preview uses a simulated API adapter and browser storage, **not real authentication, FastAPI or SQLite**. Use **Reset demo** to restore the fictional dataset. To generate another preview:

```bash
python scripts/build_preview.py
```

### Docker (optional)

```bash
docker build -t atlas-assets .
docker run --rm -e ATLAS_DEMO=1 -p 127.0.0.1:8000:8000 -v atlas-data:/app/data atlas-assets
```

The Dockerfile is included for reproducibility but was not container-tested in the development environment.

## Application screenshots

Screenshots captured by the passing automated Chromium browser integration test using fictional demo data.

### Asset dashboard

![Asset inventory dashboard](docs/screenshots/dashboard.png)

### Sign-in and role selection

![Sign-in screen](docs/screenshots/login.png)

Additional views: [Create an asset](docs/screenshots/asset-form.png) · [Mobile inventory](docs/screenshots/mobile.png).

All four images can be regenerated with the browser test below. The successful [CI run](https://github.com/Salimb00/atlas-assets/actions/runs/52573402056) includes the original screenshot artifact and test results.

## Architecture

![Application architecture](docs/architecture.png)

- **Presentation:** responsive browser UI, JavaScript state and fetch-based API calls.
- **Application:** REST endpoints, Pydantic validation and server-side role dependencies.
- **Identity:** PBKDF2-SHA256 with individual random salts, hashed random session tokens stored server-side, eight-hour expiry, HttpOnly/SameSite Strict cookie, explicit logout and a custom request header on writes to mitigate cross-site form submission. No permissive CORS.
- **Persistence:** parameterized SQLite statements, unique constraints and transaction-scoped activity logging.

## Data model

![Entity relationship diagram](docs/erd.png)

The users-to-sessions relationship is a foreign key. Activity preserves asset and actor snapshots rather than requiring a live asset or user row, so deleting equipment does not destroy its history. Asset tags are normalized to uppercase. A unique index protects non-empty serial numbers.

## API

OpenAPI: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs). Authenticate via the login endpoint, and provide `X-Atlas-Request: 1` for state-changing requests.

| Method | Path | Access |
| --- | --- | --- |
| GET | /api/health, /api/config | Public |
| POST | /api/login | Public, custom request header |
| GET | /api/me | Signed in |
| POST | /api/logout | Custom request header |
| GET | /api/assets, /api/assets/{id} | Signed in |
| POST | /api/assets | Administrator |
| PUT | /api/assets/{id} | Administrator |
| DELETE | /api/assets/{id} | Administrator |
| GET | /api/activity | Signed in |

## Testing

```bash
python -m unittest discover -s tests -v
node --test tests/frontend.test.cjs
```

The included GitHub Actions workflow runs both suites, plus an integration browser test and generates screenshots.

For local browser tests, use a fresh, disposable database and start the application in demo mode, then run in a second terminal:

```bash
pip install playwright
python -m playwright install chromium
python scripts/browser_check.py
```

The browser workflow verifies sign-in, permissions, search, filtering, creation, updates, deletion, CSV export, auditing and mobile overflow. Its screenshots are placed in `docs/screenshots/`.

## Scope and next steps

This is a local, single-workspace portfolio prototype. It is not a production-hardened asset platform. Local demo credentials must not be used in a real environment. The per-process login throttle is illustrative; a production deployment would require HTTPS, distributed throttling, SSO or MFA, centralized identity and user lifecycle, CSRF review, database migrations, backup processes, operational monitoring and security review. The activity snapshots are not a tamper-proof compliance audit log.

This project was developed with AI assistance as a portfolio learning project. Review the source and be prepared to explain the data model, API design, authentication, validation and architecture.
