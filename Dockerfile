# Image for k0s (rrchnm-systems/k8s-django app contract): Gunicorn on 8000,
# uid 10001, read-only root filesystem, media on a volume at /app/mediafiles.
FROM ghcr.io/astral-sh/uv:0.12.18@sha256:3adc3706091ce7c2fe595e669628caedd6d951551b92b258b7e7dbe06d9440bc AS uv

FROM python:3.12-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS base
COPY --from=uv /uv /uvx /bin/

# UV_PYTHON: use the image's interpreter instead of the exact .python-version pin.
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PYTHON=/usr/local/bin/python \
    UV_PROJECT_ENVIRONMENT=/venv \
    PATH=/venv/bin:$PATH \
    DJANGO_SETTINGS_MODULE=config.settings \
    DJANGO_READ_DOT_ENV_FILE=False

WORKDIR /app

# Install the locked production environment before copying application code so
# dependency layers remain cached when only source files change.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

COPY . ./

# Hermetic CI gate: no database or network; CI builds this target and discards
# it. The test suite needs PostgreSQL (django.contrib.postgres), so it is not
# run here.
FROM base AS test
ENV DJANGO_SECRET_KEY=test-only-2d9f6a1c8e4b7f3a5c0e9d2b6f8a1c4e7b3d5f9a2c6e8b1d
RUN python manage.py check \
    && python manage.py makemigrations --check --dry-run --skip-checks

FROM base AS runtime
# Empty until the shared workflow passes the triggering commit.
ARG SOURCE_SHA=""
ENV SOURCE_SHA=$SOURCE_SHA
RUN DJANGO_SECRET_KEY=build python manage.py collectstatic --no-input --skip-checks \
    && mkdir -p mediafiles && chown 10001:10001 mediafiles
USER 10001:10001
EXPOSE 8000
# No control socket: it needs a writable $HOME, and nothing here uses gunicornc.
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--threads", "4", "--access-logfile", "-", "--no-control-socket"]
