#!/bin/bash
# Automated LinkedIn job collector — runs via launchd (8 AM and 6 PM)
# Update the paths below to match your setup:
PROJECT_DIR="$HOME/Documents/job-search-automation"
PYTHON="/opt/anaconda3/bin/python"  # update to your python path (use 'which python' to find it)

cd "$PROJECT_DIR"
$PYTHON cli.py --collect --time-filter r43200 >> data/collect.log 2>&1
echo "------- Run completed at $(date) -------" >> data/collect.log
