# Compilers stay in the first stage, so a script that escapes finds no tools.
FROM python:3.12-slim-bookworm AS build
RUN apt-get update && apt-get install -y --no-install-recommends gcc pkg-config python3-dev libcairo2-dev libpango1.0-dev
COPY requirements.txt .
RUN python -m venv /venv && /venv/bin/pip install --no-cache-dir -r requirements.txt

FROM python:3.12-slim-bookworm
RUN apt-get update \
  && apt-get install -y --no-install-recommends libcairo2 libpango-1.0-0 libpangocairo-1.0-0 fontconfig fonts-dejavu-core \
  && rm -rf /var/lib/apt/lists/* \
  && useradd --uid 1000 --create-home app
COPY --from=build /venv /venv
ENV PATH=/venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY fonts/*.ttf /usr/share/fonts/recursive/
RUN fc-cache -f && python -m compileall -q /venv
WORKDIR /app
COPY src src
USER app
EXPOSE 7860
# One worker: jobs live in memory. No --proxy-headers: app.py decides which address to believe.
# No access log: it would keep visitor addresses.
CMD ["sh", "-c", "exec uvicorn src.app:app --host 0.0.0.0 --port ${PORT:-7860} --no-proxy-headers --no-server-header --no-access-log"]
