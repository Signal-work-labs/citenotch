FROM ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f AS uv
# Same CPython patch version as the audited Debian candidate. Alpine's official
# ARM64 SQLite build enables FTS5 and supplies newer vendor-patched sqlite-libs.
FROM python:3.13.18-alpine3.25@sha256:2dafa4c95926379dcc636436837cce19e084c7c42cf65f141e011529febca06e AS base
# Retain the digest-pinned base but require the published Alpine 3.25 security
# fixes (CVE-2026-124747 and CVE-2026-119586) from its signed package repository.
RUN apk add --no-cache \
    'busybox>=1.38.0-r12' 'busybox-binsh>=1.38.0-r12' \
    'ssl_client>=1.38.0-r12' 'sqlite-libs>=3.54.1-r1' \
    && apk info -v busybox busybox-binsh ssl_client sqlite-libs
FROM base AS build
WORKDIR /app
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN uv sync --locked --extra web --no-editable --no-cache && uv pip check --python /opt/venv/bin/python

FROM base AS runtime
# Runtime is immutable: it has no package-install step. Remove the complete
# unused pip distribution and bundled ensurepip wheel (not just SBOM metadata).
RUN /usr/local/bin/python -m pip uninstall --yes pip \
    && rm -rf /usr/local/lib/python3.13/ensurepip \
    && rm -f /usr/local/bin/pip /usr/local/bin/pip3 /usr/local/bin/pip3.13 \
    && /usr/local/bin/python -c 'import importlib.util as u; assert u.find_spec("pip") is None and u.find_spec("ensurepip") is None'
WORKDIR /app
COPY --from=build /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
COPY pyproject.toml README.md ./
COPY src ./src
COPY data ./data
COPY examples ./examples
COPY scripts ./scripts
ENTRYPOINT ["python", "-m", "claimcheck"]
CMD ["bench"]

# Optional, separately scanned OCR candidate. Default image stays unchanged.
FROM runtime AS ocr-candidate
RUN apk add --no-cache poppler-utils=25.12.0-r1 tesseract-ocr=5.5.5-r0 tesseract-ocr-data-eng=5.5.5-r0
ENV CLAIMCHECK_ENABLE_OCR=1
FROM runtime AS default
