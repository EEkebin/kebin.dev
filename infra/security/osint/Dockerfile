FROM python:3.13-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
        libxml2 libxslt1.1 zlib1g \
    && rm -rf /var/lib/apt/lists/*

# NOTE: the PyPI "theHarvester" package is a 0.0.1 placeholder (no CLI); the
# real tool is installed from the GitHub release tag (v4.11.1 requires py>=3.12).
RUN pip install --no-cache-dir fastmcp httpx \
    "theHarvester @ https://github.com/laramies/theHarvester/archive/refs/tags/4.11.1.tar.gz"

WORKDIR /app
COPY server.py .

ENV OSINT_PORT=8910
EXPOSE 8910
CMD ["python", "server.py"]
