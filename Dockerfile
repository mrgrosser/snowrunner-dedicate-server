FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    SR_DATA_DIR=/srv/data SR_CONFIG_DIR=/srv/config
WORKDIR /app
COPY requirements.txt .
RUN python -m pip install --disable-pip-version-check --no-cache-dir --only-binary=:all: --require-hashes -r requirements.txt \
    && groupadd --gid 10001 snowrunner && useradd --uid 10001 --gid 10001 --no-create-home snowrunner \
    && install -d -m 0700 -o snowrunner -g snowrunner /srv/config /srv/data
COPY server/ server/
COPY web/ web/
COPY deployment/healthcheck.py deployment/healthcheck.py
# The deployment checkout can have umask 077. Only application code is in /app.
RUN chmod -R a+rX /app
ARG SR_GIT_REVISION=unknown
LABEL org.opencontainers.image.title="SnowRunner standalone server" \
      org.opencontainers.image.revision="$SR_GIT_REVISION"
ENV SR_GIT_REVISION=$SR_GIT_REVISION
USER 10001:10001
HEALTHCHECK --interval=10s --timeout=5s --start-period=20s --retries=3 CMD ["python","deployment/healthcheck.py"]
ENTRYPOINT ["python","server/runtime.py"]
