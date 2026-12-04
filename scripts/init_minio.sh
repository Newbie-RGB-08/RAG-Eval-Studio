#!/bin/sh
# MinIO bucket 初始化（幂等）
set -e
until mc alias set local http://minio:9000 "${MINIO_ACCESS_KEY:-minioadmin}" "${MINIO_SECRET_KEY:-minioadmin}" >/dev/null 2>&1; do sleep 2; done
mc mb --ignore-existing "local/${MINIO_BUCKET:-rag-docs}"
