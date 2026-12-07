# The contributor environment (#22).
#
# Pinned by digest, not by tag: a moved tag must never change what a contributor or CI runs.
# python:3.12-slim, digest from Docker Hub on 2026-12-07.
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONUNBUFFERED=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

# git for the project's own tooling, and the C toolchain some wheels still need.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential \
        ca-certificates \
        curl \
        git \
        tzdata \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /workspace
COPY . /workspace

# The package, the dev extra and the browser extra in one layer. Editable, so a contributor's
# edit is live; the workspace mount replaces the copy at run time, not at build time.
RUN python -m pip install --upgrade pip \
    && python -m pip install -e ".[dev,browser]"

# Chromium plus the system libraries it needs, in the image, not in postCreateCommand: a rebuild
# that re-downloaded 150 MB every time would be the slowest part of the container.
RUN python -m playwright install --with-deps chromium \
    && python -m pip cache purge

# The same base image runs the suite here and in CI, so "works in the container" is a claim with
# evidence behind it rather than a hope.
CMD ["python", "-m", "pytest", "-q"]
