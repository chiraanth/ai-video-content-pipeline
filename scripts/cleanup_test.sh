#!/bin/bash
set -e

PROJECT_DIR="/home/fury/Projects/ai-video-content-pipeline"
cd "$PROJECT_DIR"

echo "Cleaning test artifacts..."
rm -rf projects/test-script-quality/assets/
rm -rf projects/vision-test/assets/

echo "Cleanup complete."
