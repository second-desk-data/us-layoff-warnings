# US Layoff Warnings MCP server — container for directory safety and
# quality checks (Glama) and for anyone who prefers running it boxed.
# The server is self-contained: the 2022 sample dataset ships in
# data/ and no environment variables or API keys are needed.
FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# stdio transport is the server default, as in the README run command.
CMD ["python3", "mcp_server.py"]
