#!/bin/bash

# Get the directory where this script is located
DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"

# Change to that directory
cd "$DIR"

# Print header
echo "============================================================"
echo "📚 Kindle to Notion - Web Interface"
echo "============================================================"
echo ""
echo "Starting server..."
echo ""

# Start the Flask app
python3 app.py

# Keep terminal open if there's an error
read -p "Press Enter to close..."
