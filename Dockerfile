# Chainguard's Python: the image that runs has no shell and no package manager.
# Both are pinned by digest; bump them together (see README).
FROM cgr.dev/chainguard/python:latest@sha256:eab23edc9a9c42351600f625c2270b784dd114dc90af8f0ae3ec37436f9f6af9 AS runtime

FROM cgr.dev/chainguard/python:latest-dev@sha256:b9cabe396188a17d474a24306eef77ae8301e4364fa4f6104eec458ffb99eb10 AS build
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
