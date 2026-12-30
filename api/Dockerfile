FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /srv

COPY requirements.txt ./
RUN pip install -r requirements.txt

COPY app ./app
COPY scripts ./scripts

RUN useradd --system --uid 10001 medlattice \
    && chown -R medlattice:medlattice /srv
USER medlattice

EXPOSE 8000

# Migrations are idempotent; the demo bootstrap refuses to run without DEMO_*_PASSWORD values.
CMD ["sh", "-c", "python -m app.migrations.runner && python scripts/bootstrap_demo.py && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
