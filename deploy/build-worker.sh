#!/bin/sh
set -eu
cd "$(dirname "$0")/../web"
npm ci
npm test
npm run build
