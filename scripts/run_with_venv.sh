#!/bin/bash
set -e

PROJECT_DIR="/home/fury/Projects/ai-video-content-pipeline"
cd "$PROJECT_DIR"

# Activate venv
if [ ! -d "venv" ]; then
    echo "Error: venv not found. Run: python3 -m venv venv"
    exit 1
fi

source venv/bin/activate

# Run command
"$@"
