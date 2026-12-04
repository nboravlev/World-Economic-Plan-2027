FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Copy the project, then install it in editable mode. This also makes host-mounted
# source changes visible to Python when using the Compose development workflow.
COPY . .
RUN python -m pip install --upgrade pip \
    && python -m pip install -e ".[dev]"

ENTRYPOINT ["python"]
CMD ["-m", "pytest"]
