# Chainguard's Python: the image that runs has no shell and no package manager.
# Both are pinned by digest; bump them together (see README).
FROM cgr.dev/chainguard/python:latest@sha256:07604424bf6426df2ad2f71f054ffa896a2a3a5a030a90cbcb6e79d1ae787b86 AS runtime

FROM cgr.dev/chainguard/python:latest-dev@sha256:a39dc6173d8f219078896da3de7c3caa428688c378a97962e5b9d0b93e659431 AS build
USER root
WORKDIR /app
COPY backend/requirements.txt .
RUN python -m venv venv \
 && venv/bin/pip install --no-cache-dir --require-hashes --only-binary=:all: -r requirements.txt \
 && venv/bin/python -m pip uninstall -y pip \
 && rm requirements.txt && mkdir data && chown 10001:10001 data
# Nothing here uses SQLite, so leave the library and its CVEs out of the image,
# and out of the package list so that scanners see what is really there.
COPY --from=runtime / /rootfs
RUN set -eu; cd /rootfs; \
    find usr/lib -name 'libsqlite3.so*' -delete; \
    find usr/lib -name '_sqlite3*.so' -delete; \
    db=$(find usr/lib/apk lib/apk -name installed -type f 2>/dev/null | head -n1); \
    awk 'BEGIN{RS="";ORS="\n\n"} !/(^|\n)P:sqlite-libs(\n|$)/' "$db" > /tmp/db; cat /tmp/db > "$db"; \
    ! find . -name 'libsqlite3*' | grep .

FROM scratch
COPY --from=build /rootfs /
WORKDIR /app
COPY --from=build /app /app
COPY LICENSE .
COPY backend backend
COPY frontend frontend
USER 10001:10001
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
EXPOSE 8080
ENTRYPOINT ["/app/venv/bin/python", "-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8080", "--no-access-log", "--no-server-header"]
