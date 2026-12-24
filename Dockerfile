FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY . .

RUN useradd --create-home --shell /bin/bash ranuser && \
    chown -R ranuser:ranuser /app
USER ranuser

EXPOSE 8080

HEALTHCHECK --interval=15s --timeout=3s --start-period=5s --retries=3 \
  CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=2)" || exit 1

CMD ["python3", "-m", "openran.cli", "serve", "--host", "0.0.0.0", "--port", "8080", "--db", "/tmp/openran_6g.db"]
