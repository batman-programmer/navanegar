FROM node:22-bookworm-slim AS ui
ENV NEXT_TELEMETRY_DISABLED=1
WORKDIR /ui
COPY web/package.json ./
RUN npm install --no-audit --no-fund
COPY web/ .
RUN npm run build

FROM rust:1-bookworm AS engine
ARG TINYASR_REF=main
RUN apt-get update && apt-get install -y --no-install-recommends python3 ffmpeg espeak-ng
WORKDIR /src
RUN git init && git remote add origin https://github.com/dkaraush/tinyasr.git && \
    git config core.sparseCheckout true && \
    printf '/*\n!/models/**\n/models/**/fa.tzf*\n/models/**/en-fa.tzf*\n/models/**/silero_vad.onnx*\n' > .git/info/sparse-checkout && \
    git fetch --filter=blob:none --depth=1 origin "$TINYASR_REF" && git checkout --detach FETCH_HEAD && \
    mkdir /models && git rev-parse HEAD > /models/commit && \
    cp LICENSE include/tinyasr.h /models/ && \
    for name in fa.tzf en-fa.tzf silero_vad.onnx; do \
      f="$(find models -type f \( -name "$name.gz" -o -name "$name" \) | head -1)"; \
      test -n "$f" || exit 1; \
      if gzip -t "$f" 2>/dev/null; then gzip -dc "$f" > "/models/$name"; else cp "$f" "/models/$name"; fi; \
    done
RUN cargo rustc --release --features c-api --lib --crate-type cdylib && cp target/release/libtinyasr.so /models/
WORKDIR /compat
COPY server/Cargo.toml server/bridge.rs server/media.py server/engine.py ./
RUN espeak-ng -v fa -s 130 -w /tmp/fa.wav 'سلام دوستان امروز می خواهیم درباره زبان فارسی صحبت کنیم. حال شما چطور است؟' && \
    (timeout 90 python3 engine.py || (echo 'Testing TinyASR Rust compatibility adapter' && \
    cargo build --release && cp target/release/libwordbridge.so /models/ && touch /models/bridge && timeout 90 python3 engine.py))

FROM python:3.12-slim-bookworm AS gateway
RUN mkdir /run/navpg && chown 10001:10001 /run/navpg && chmod 700 /run/navpg
COPY server/pg_relay.py /pg_relay.py
USER 10001:10001
CMD ["python","/pg_relay.py","gateway"]

FROM python:3.12-slim-bookworm AS base
RUN pip install --no-cache-dir "psycopg[binary,pool]>=3.2.6,<3.4"
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN mkdir /data && chown 10001:10001 /data && chmod 700 /data
COPY server/database.py server/postgres.sql server/backoffice.py server/storage.py server/projects.py server/media.py ./

FROM base AS worker
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
COPY --from=engine /models /models
COPY server/pg_relay.py server/worker.py server/engine.py server/test_core.py ./
USER 10001:10001
RUN python -m unittest -v test_core
CMD ["python","worker.py"]

FROM base AS api
RUN pip install --no-cache-dir "fastapi>=0.120,<1" "uvicorn>=0.35,<1" "httpx>=0.28,<0.29"
COPY server/migrate.py server/accounts.py server/google_login.py server/admin.py server/test_admin.py server/api.py server/test_api.py ./
COPY --from=ui /ui/out /static
USER 10001:10001
RUN APP_ENV=development python -m unittest -v test_api test_admin
CMD ["uvicorn","api:app","--host","0.0.0.0","--port","8080","--no-access-log","--no-proxy-headers"]
