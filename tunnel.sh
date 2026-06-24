#!/bin/bash
# Quick tunnel for youtube-noads using localhost.run (no install needed)
# Usage: bash tunnel.sh

echo "=== youtube-noads Tunnel Setup ==="
echo ""
echo "Starting tunnel via localhost.run..."
echo "Your app will be accessible at a public URL"
echo ""
echo "Press Ctrl+C to stop the tunnel"
echo ""

# Check if server is running
if ! curl -s http://localhost:8765 > /dev/null 2>&1; then
    echo "⚠️  Server not running on port 8765"
    echo "Starting server first..."
    cd "$(dirname "$0")"
    python app.py &
    SERVER_PID=$!
    sleep 3
    echo "Server started (PID: $SERVER_PID)"
fi

# Start tunnel
echo ""
echo "🚀 Connecting to localhost.run..."
echo ""
ssh -R 80:localhost:8765 nokey@localhost.run

echo ""
echo "Tunnel closed"
