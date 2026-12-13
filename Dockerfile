# The agent. The simulator is separate and runs from its own supplied image and compose file.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 AGENT_HOST=0.0.0.0 AGENT_PORT=9000
WORKDIR /app
RUN useradd --create-home --uid 10001 agent
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY policy ./policy
COPY prompts ./prompts
COPY verify_chain.py ./
RUN mkdir -p /app/var && chown -R agent:agent /app/var
USER agent
EXPOSE 9000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:9000/health')" || exit 1
CMD ["python", "-m", "app"]
