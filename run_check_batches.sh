#!/bin/bash
# Check pending Anthropic batches and collect results — runs every 30 min via launchd
# Update the paths below to match your setup:
PROJECT_DIR="$HOME/Documents/job-search-automation"
PYTHON="python"  # or full path like /opt/anaconda3/bin/python, /usr/local/bin/python3, etc.

cd "$PROJECT_DIR"
$PYTHON cli.py --check-batches >> data/batch_check.log 2>&1
echo "------- Check completed at $(date) -------" >> data/batch_check.log
