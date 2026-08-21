#!/usr/bin/env bash
# Stages the Azure Functions deployment package: application source,
# host.json, the function_app.py entry-point shim, and vendored runtime
# dependencies - mirrors deployment/aws/build.sh's approach and rationale
# (a visible, debuggable manual step; terraform apply does not run this
# automatically).
#
# Dependencies are vendored into .python_packages/lib/site-packages, the
# documented location Azure Functions' Python worker uses for pre-built
# packages when remote (Oryx) build is skipped
# (SCM_DO_BUILD_DURING_DEPLOYMENT=false, set in lambda.tf's Azure
# counterpart). This has not been verified against a real deployment yet -
# see TODO.md.
#
# --platform/--only-binary lets this run from any host OS and still
# produce Linux-x86_64-compatible wheels for the Functions runtime.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
BUILD_DIR="$SCRIPT_DIR/build/package"
DEPS_DIR="$BUILD_DIR/.python_packages/lib/site-packages"

rm -rf "$BUILD_DIR"
mkdir -p "$DEPS_DIR"

pip install \
  --platform manylinux2014_x86_64 \
  --python-version 3.13 \
  --implementation cp \
  --only-binary=:all: \
  --target "$DEPS_DIR" \
  -r "$SCRIPT_DIR/requirements.txt"

cp -r "$REPO_ROOT/src/crd" "$BUILD_DIR/crd"
cp "$SCRIPT_DIR/host.json" "$BUILD_DIR/host.json"
cp "$SCRIPT_DIR/function_app.py" "$BUILD_DIR/function_app.py"
cp "$SCRIPT_DIR/requirements.txt" "$BUILD_DIR/requirements.txt"

echo "Azure Functions package staged at $BUILD_DIR"
