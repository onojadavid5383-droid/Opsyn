#!/usr/bin/env sh
# ============================================================
# Regenerate requirements.txt / requirements-dev.txt from the .in files.
# Run inside python:3.12-slim on linux/amd64 (the image and CI target) so the
# resolution matches what is installed there:  make lock
# ============================================================
set -eu
cd "$(dirname "$0")/.."
pip install --quiet --disable-pip-version-check "pip-tools>=7.4,<8"
pip-compile --quiet --generate-hashes --allow-unsafe --strip-extras \
    --output-file requirements.txt requirements.in
pip-compile --quiet --generate-hashes --allow-unsafe --strip-extras \
    --output-file requirements-dev.txt requirements-dev.in
echo "locked: $(grep -c '==' requirements.txt) runtime, $(grep -c '==' requirements-dev.txt) dev packages"
