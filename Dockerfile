FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir ".[server]"

COPY config ./config

RUN useradd --create-home app && mkdir -p var && chown app var
USER app

EXPOSE 8000
CMD ["uvicorn", "codemod_gateway.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
