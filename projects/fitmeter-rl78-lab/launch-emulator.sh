#!/bin/sh
cd "$PROJECT_WORKSPACE/outputs/fitmeter-rl78-lab" || exit 1
mkdir -p "$PROJECT_WORKSPACE/outputs/fitmeter-rl78-lab/results/interactive-meter" || exit 1
exec /usr/bin/flock -n "$PROJECT_WORKSPACE/outputs/fitmeter-rl78-lab/results/interactive-meter/.gui.lock" /usr/bin/python3 "$PROJECT_WORKSPACE/outputs/fitmeter-rl78-lab/emulator_window.py" "$@"
