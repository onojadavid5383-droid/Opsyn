#!/usr/bin/env bash
# ============================================================
# OPSYN DEPLOY — infrastructure/deploy/deploy.sh
#
# Runs ON THE SERVER, from the deploy directory, which holds:
#   docker-compose.prod.yml, infrastructure/nginx/*.conf,
#   .env (secrets + OPSYN_IMAGE_PREFIX), ssl/opsyn.crt, ssl/opsyn.key
#
# Usage:  infrastructure/deploy/deploy.sh <image-tag>
#   OPSYN_SKIP_PULL=1  use images already present (local rehearsal)
#
# CI copies the files and runs this over SSH; running it by hand does
# exactly the same thing. It only reports success after the new
# version answers /health through nginx with every dependency up.
# ============================================================
set -euo pipefail

TAG="${1:?usage: deploy.sh <image-tag>}"
cd "$(dirname "$0")/../.."
export OPSYN_TAG="$TAG"
compose=(docker compose -f docker-compose.prod.yml)

fail() { echo "DEPLOY FAILED: $*" >&2; exit 1; }

[[ -f .env ]]           || fail ".env not found in $(pwd)"
[[ -f ssl/opsyn.crt ]]  || fail "ssl/opsyn.crt not found"
[[ -f ssl/opsyn.key ]]  || fail "ssl/opsyn.key not found"

echo "==> Validating configuration for tag $TAG"
"${compose[@]}" config -q || fail "compose configuration invalid (see message above)"

if [[ "${OPSYN_SKIP_PULL:-0}" != "1" ]]; then
    echo "==> Pulling images"
    "${compose[@]}" pull --quiet backend web || fail "could not pull images for tag $TAG"
fi

echo "==> Starting data services"
"${compose[@]}" up -d --wait postgres redis || fail "postgres/redis did not become healthy"

echo "==> Running migrations"
"${compose[@]}" run --rm migrate || fail "migrations failed; the previous version is still serving"

echo "==> Starting application"
"${compose[@]}" up -d --wait --remove-orphans backend celery celery-beat web \
    || fail "new version did not become healthy -- check: docker compose -f docker-compose.prod.yml logs"

echo "==> Verifying through nginx"
# Same precedence as Compose: shell environment, then .env, then the default.
port="${OPSYN_HTTPS_PORT:-$(sed -n 's/^OPSYN_HTTPS_PORT=//p' .env | tail -n1)}"
port="${port:-443}"
health=$(curl -fsSk --max-time 15 "https://localhost:${port}/health") \
    || fail "https://localhost:${port}/health did not answer 200"
grep -q '"status":"healthy"' <<<"$health" || fail "health reports degraded: $health"

running=$("${compose[@]}" images backend --format json | grep -o "\"Tag\":\"[^\"]*\"" | head -1)
[[ "$running" == "\"Tag\":\"$TAG\"" ]] || fail "backend is running $running, expected $TAG"

[[ -f .deployed_tag ]] && cp .deployed_tag .previous_tag
echo "$TAG" > .deployed_tag
echo "==> Deployed $TAG ($health)"

# A fresh install has no users, and seeds refuse to run in production.
users=$("${compose[@]}" exec -T postgres psql -U opsyn -d opsyn -tAc "SELECT count(*) FROM users" 2>/dev/null || echo "?")
if [[ "${users//[[:space:]]/}" == "0" ]]; then
    echo "==> No users yet. Create the first organisation and admin:"
    echo "    OPSYN_TAG=$TAG docker compose -f docker-compose.prod.yml run --rm -it backend python -m scripts.create_platform_admin \\"
    echo "        --org-name \"Your Org\" --slug your-org --email you@example.com --first-name First --last-name Last"
fi
