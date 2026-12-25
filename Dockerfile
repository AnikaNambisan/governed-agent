# Isolated environment for running the tests (agent.py --sandbox docker).
# The agent itself stays on the host, because it needs the network to call Claude.
FROM python:3.13-slim
RUN pip install --no-cache-dir "pytest>=8,<10"
WORKDIR /work
