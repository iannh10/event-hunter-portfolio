FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt \
    && python -c "from mcp.server.fastmcp import FastMCP; print('MCP SDK v1 import verified')" \
    && playwright install --with-deps chromium

COPY . .

ENV MCP_TRANSPORT=http

CMD ["python", "scraper/mcp_server.py"]
