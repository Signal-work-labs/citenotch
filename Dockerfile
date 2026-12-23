FROM ghcr.io/astral-sh/uv:0.11.21@sha256:ff07b86af50d4d9391d9daf4ff89ce427bc544f9aae87057e69a1cc0aa369946 AS uv
# Same CPython patch version as the audited Debian candidate. Alpine's official
# ARM64 SQLite build enables FTS5 and supplies newer vendor-patched sqlite-libs.
FROM python:3.13.18-alpine3.25@sha256:2dafa4c95926379dcc636436837cce19e084c7c42cf65f141e011529febca06e AS base
FROM base AS build
WORKDIR /app
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN uv sync --locked --extra web --no-editable --no-cache && uv pip check --python /opt/venv/bin/python

FROM base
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
