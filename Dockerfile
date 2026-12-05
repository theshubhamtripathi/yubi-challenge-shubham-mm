# Base image pinned by digest so the grader's build is bit-for-bit the one tested here.
# Digest obtained via: docker pull python:3.12.7-slim-bookworm && docker inspect ...
FROM python:3.12.7-slim-bookworm@sha256:60d9996b6a8a3689d36db740b49f4327be3be09a21122bd02fb8895abb38b50d

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Copy the lockfile first so the dependency layer is cached across source edits.
COPY requirements-runtime.lock ./
RUN pip install -r requirements-runtime.lock

# Project metadata + source, installed without re-resolving dependencies.
COPY pyproject.toml README.md ./
COPY src ./src
COPY configs ./configs
COPY data ./data
RUN pip install --no-deps -e .

# Run as a non-root user.
RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/reports && chown -R appuser:appuser /app
USER appuser

# Default: the demo profile. `make run` builds this image and runs it.
ENTRYPOINT ["mm"]
CMD ["run", "--profile", "demo"]
