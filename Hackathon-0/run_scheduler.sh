#!/bin/bash
# AI Employee Scheduler - Unix Launcher

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "Starting AI Employee Scheduler..."
echo ""

# Check for virtual environment
if [ -d "venv" ]; then
    echo "Activating virtual environment..."
    source venv/bin/activate
fi

# Run scheduler
python3 scripts/run_ai_employee.py --mode once "$@"

if [ $? -ne 0 ]; then
    echo ""
    echo "Error occurred! Check Logs/ for details."
    exit 1
fi

echo ""
echo "Done!"
