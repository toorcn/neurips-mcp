FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    NEURIPS_TRANSPORT=http \
    HOST=0.0.0.0 \
    PORT=8000 \
    NEURIPS_CACHE_DIR=/data/cache

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install .

RUN mkdir -p /data/cache && useradd -m app && chown -R app /data
USER app

EXPOSE 8000
ENTRYPOINT ["neurips-mcp"]
CMD ["--transport", "http", "--host", "0.0.0.0", "--port", "8000"]
