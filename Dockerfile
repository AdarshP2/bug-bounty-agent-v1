FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    BOUNTY_AGENT_MCP_HOST=0.0.0.0 \
    BOUNTY_AGENT_MCP_PORT=8000 \
    PIP_DEFAULT_TIMEOUT=60 \
    PIP_RETRIES=5

WORKDIR /app

RUN groupadd --system app && useradd --system --gid app --home-dir /app app

COPY pyproject.toml README.md ./
COPY src/ ./src/
RUN python -m pip install --disable-pip-version-check --timeout 60 --retries 5 --no-cache-dir .

USER app

EXPOSE 8000

CMD ["work-scout-mcp", "--transport", "streamable-http"]
