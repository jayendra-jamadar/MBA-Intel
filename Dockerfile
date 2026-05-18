FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MBAINTEL_ENV=production \
    MBAINTEL_HOST=0.0.0.0 \
    MBAINTEL_PORT=8100

WORKDIR /app

RUN useradd --create-home --shell /usr/sbin/nologin mbaintel

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
RUN mkdir -p /app/data && chown -R mbaintel:mbaintel /app

USER mbaintel

EXPOSE 8100

CMD ["python", "backend/run.py"]
