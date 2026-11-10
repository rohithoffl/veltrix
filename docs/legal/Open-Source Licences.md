> **TEMPLATE.** Direct dependencies below come from `backend/requirements.txt` and `frontend/package.json` at the pinned versions. Licences were read from the installed packages. Transitive dependencies are not listed; before publishing, generate the full list (`pip-licenses` for Python, `license-checker` for npm) and keep it with the release. Have a lawyer review anything not permissive.

# Open-Source Licences

## Backend (Python)

| Package | Version | Licence |
|---|---|---|
| FastAPI | 0.162.2 | MIT |
| Starlette | 1.7.0 | BSD-3-Clause |
| Uvicorn | 0.54.0 | BSD-3-Clause |
| SQLAlchemy | 2.1.8 | MIT |
| psycopg | 3.3.8 | **LGPL-3.0** |
| PyJWT | 2.15.1 | MIT |
| bcrypt | 5.0.0 | Apache-2.0 |
| Requests | 2.34.2 | Apache-2.0 |
| Pydantic | 2.14.3 | MIT |
| cryptography | 50.0.2 | Apache-2.0 OR BSD-3-Clause |
| ReportLab | 5.1.0 | BSD |
| Pillow | 13.0.0 | MIT-CMU (HPND) |

## Frontend (JavaScript)

| Package | Version | Licence |
|---|---|---|
| React, React DOM | 18.3.1 | MIT |
| React Router | 6.26.2 | MIT |
| Recharts | 3.2.1 | MIT |
| qrcode | 1.5.4 | MIT |
| Instrument Sans (via @fontsource-variable) | 5.3.0 | SIL OFL 1.1 |
| Doto (via @fontsource) | 5.3.0 | SIL OFL 1.1 |

Build tools (Vite and plugins) are used to build the app and are not shipped to users; confirm their licences in the full report.

## What to watch

- **LGPL-3.0 (psycopg)**: Veltrix uses it as an unmodified library installed from PyPI and does not distribute it to customers (it runs on our server). If the backend is ever delivered to a client to run themselves, provide the LGPL notice and a way to replace the library.
- **SIL OFL (fonts)**: free to use and bundle; the fonts may not be sold on their own. Keep the licence file with the font files.
- **Copyleft (GPL/AGPL)**: none among the direct dependencies. Do not add one without legal advice.

## Notices

Keep each package's copyright and licence text in the distribution as the licences require (the build includes them in `node_modules` and the Python environment; add a `THIRD_PARTY_NOTICES` file to public releases).
