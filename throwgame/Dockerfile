# syntax=docker/dockerfile:1-labs
FROM python:3.15-slim

WORKDIR /app

COPY requirements.txt .
RUN --security=insecure pip install --no-cache-dir -r requirements.txt

COPY src/throwgame ./throwgame

ARG BOT_UID=1000
RUN mkdir -p /app/data && \
    useradd --create-home --uid "${BOT_UID}" botuser && \
    chown -R botuser:botuser /app

USER botuser

CMD ["python", "-B", "-u", "-m", "throwgame"]
