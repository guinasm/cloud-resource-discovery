#!/usr/bin/env bash
# Stages the Lambda deployment package: application source + vendored
# runtime dependencies (pydantic, pydantic-settings, aws-lambda-powertools,
# openpyxl). boto3 ships with the Lambda runtime already and is not vendored.
# openpyxl is a pure-Python package with a universal wheel (py2.py3-none-any)
# - it has no compiled extensions, so vendoring it carries none of the
# --platform/manylinux implications the other, potentially-compiled
# dependencies below need to worry about.
#
# Run this before `terraform apply` (or after any dependency/source change).
# `terraform apply` does NOT run this automatically - see TODO.md for why
# that was a deliberate choice, not an oversight.
#
# --platform/--only-binary lets this run from any host OS (Windows, macOS,
# Linux) and still produce Linux-x86_64-compatible wheels for the Lambda
# runtime, without needing a Linux machine to build on.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
BUILD_DIR="$SCRIPT_DIR/build/package"

rm -rf "$BUILD_DIR"
mkdir -p "$BUILD_DIR"

pip install \
  --platform manylinux2014_x86_64 \
  --python-version 3.13 \
  --implementation cp \
  --only-binary=:all: \
  --target "$BUILD_DIR" \
  "pydantic>=2.7" "pydantic-settings>=2.3" "aws-lambda-powertools>=2.40" "openpyxl>=3.1"

cp -r "$REPO_ROOT/src/crd" "$BUILD_DIR/crd"

echo "Lambda package staged at $BUILD_DIR"
