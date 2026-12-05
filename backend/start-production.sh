#!/usr/bin/env sh
set -eu
flask --app backend.app init-db
if [ -f "${ML_ARTIFACT_DIR:-backend/ml/artifacts}/model_metadata.json" ]; then
    flask --app backend.app train-priority --reuse
fi
exec gunicorn 'backend.app:create_app()' --bind "${BIND_HOST:-0.0.0.0}:${PORT:-5001}" --workers "${WEB_CONCURRENCY:-2}" --timeout 100 --access-logfile - --no-control-socket
