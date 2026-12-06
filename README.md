# Find My Course — Online Course Finder and Comparison System

A Python/Flask web application that searches, normalizes, filters, and compares online courses across multiple learning providers from a single interface, with direct links to official course pages.

## Features

- **Unified Course Search**: Search by topic or keyword across configured providers in parallel.
- **Modular Provider Adapters** (`adapters/`):
  - **Microsoft Learn** (`mslearn`): Live integration using the public Microsoft Learn Catalog API (no API key required).
  - **Coursera** (`coursera`) & **Udemy** (`udemy`): Official API-ready adapters via environment variables, with controlled sample dataset fallback when API keys are not configured.
  - **edX Sample Catalog** (`edx_sample`): Controlled open-courseware sample dataset for cross-platform comparison.
- **Strict Data Normalization (`DataNormalizer`)**: Maps heterogeneous fields into a common `Course` schema. Missing attributes are displayed honestly as *Not available* or *Not specified* rather than guessed.
- **Filtering, Sorting & Side-by-Side Comparison**: Filter by provider, free/paid status, max price, level, duration, and certificate availability; sort results; and compare 2–4 courses side by side.
- **Fault Isolation & Caching**: Per-provider timeouts and error handling ensure one failing or slow provider does not block results from healthy providers. SQLite (`find_my_course.db`) stores normalized metadata, search logs, provider settings, and short-lived response cache entries.
- **Provider Settings (`/admin`)**: Enable/disable providers, run integration health checks, and purge expired cache entries.

## Project Structure

```text
find-my-course/
├── app.py                     # Flask application factory & HTTP routes
├── config.py                  # Environment-based configuration
├── controller.py              # SearchController (parallel fetch, filter, sort, cache)
├── models.py                  # Course & FilterCriteria domain models
├── normalizer.py              # DataNormalizer for heterogeneous provider payloads
├── repository.py              # SQLite CourseRepository (Course, Provider, SearchLog, CacheEntry)
├── adapters/
│   ├── base.py                # ProviderAdapter ABC & AdapterResult
│   ├── mslearn_adapter.py     # Microsoft Learn public Catalog API adapter
│   ├── coursera_adapter.py    # Coursera API / sample fallback adapter
│   ├── udemy_adapter.py       # Udemy API / sample fallback adapter
│   ├── edx_sample_adapter.py  # Controlled edX sample catalog adapter
│   └── sample_catalog.py      # Controlled sample datasets
├── templates/
│   ├── base.html
│   ├── index.html             # Search, filter, details modal, comparison modal
│   └── admin.html             # Provider settings & integration status
├── static/
│   ├── css/style.css
│   └── js/app.js
├── tests/
│   └── test_find_my_course.py # Automated test suite
├── requirements.txt
└── .env.example
```

## Setup & Running Locally

1. **Ensure Python 3.10+ is installed** (`python --version`).
2. **Create and activate a virtual environment**:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
3. **Install dependencies**:
   ```powershell
   pip install -r requirements.txt
   ```
4. **Optional environment configuration**:
   Copy `.env.example` to `.env` if you want to configure official Coursera/Udemy API keys or disable sample fallback.
5. **Run the application**:
   ```powershell
   python app.py
   ```
   Then open <http://127.0.0.1:5000> in your browser.

## Running Tests

```powershell
pytest -v
```
