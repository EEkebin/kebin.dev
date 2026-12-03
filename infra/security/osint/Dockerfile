FROM python:3.13-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
        libxml2 libxslt1.1 zlib1g \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir fastmcp httpx theHarvester

WORKDIR /app
COPY server.py .

ENV OSINT_PORT=8910
EXPOSE 8910
CMD ["python", "server.py"]
