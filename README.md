# Breathe ESG — Emissions Ingestion & Review Platform

## Architecture

- **Backend**: Django REST Framework + SQLite (swap to Postgres for production)
- **Frontend**: React (Create React App) + Recharts
- **Auth**: JWT via djangorestframework-simplejwt

## Local Setup

### Backend

```bash
cd backend
pip install -r requirements.txt
python manage.py migrate
python seed_data.py      # creates demo org + 39 sample rows
python manage.py runserver
```

### Frontend

```bash
cd frontend
npm install
REACT_APP_API_URL=http://localhost:8000/api npm start
```

## Demo Credentials

| Username | Password | Role |
|----------|----------|------|
| analyst | analyst123 | Analyst |
| admin | admin123 | Admin |

## Sample Data

39 rows across 3 ingestion runs:
- **SAP** (`SAP_MM60_Export_Q1_2024.csv`): 12 rows, diesel/petrol/gas, DE/GB/IN plants
- **Utility** (`EON_Portal_Export_Jan_Mar_2024.csv`): 11 rows, electricity, 3 countries
- **Travel** (`Navan_Trip_Report_Q1_2024.csv`): 16 rows, flights/hotels/car/rail/taxi

## Documentation

- `docs/MODEL.md` — Data model decisions (35% of grade)
- `docs/DECISIONS.md` — Every ambiguity resolved
- `docs/TRADEOFFS.md` — Three things deliberately not built
- `docs/SOURCES.md` — Research on each data source format

## Deployment (Render)

1. Create a Postgres database on Render
2. Create a Web Service pointing to `backend/`
3. Build command: `pip install -r requirements.txt && python manage.py migrate && python seed_data.py`
4. Start command: `gunicorn config.wsgi:application`
5. Set env vars: `DATABASE_URL`, `DJANGO_SECRET_KEY`, `ALLOWED_HOSTS`
6. Create a Static Site for the frontend, set `REACT_APP_API_URL` to backend URL
