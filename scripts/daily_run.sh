#!/bin/bash
# Backward compatibility wrapper delegating to root daily_run.sh
cd "$(dirname "$0")/.." || exit 1
exec bash ./daily_run.sh "$@"
