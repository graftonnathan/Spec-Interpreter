#!/bin/bash
# Spec Interpreter - Start Script
# Starts both backend and frontend

PROJECT_DIR="/home/molten/.openclaw/workspace/PROJECTS/spec-interpreter"
LOG_DIR="/tmp"
BACKEND_PIDFILE="/tmp/spec-interpreter-backend.pid"
FRONTEND_PIDFILE="/tmp/spec-interpreter-frontend.pid"

echo "=== Starting Spec Interpreter ==="

# Kill any existing instances
echo "Stopping existing instances..."
if [ -f "$BACKEND_PIDFILE" ]; then
    kill $(cat "$BACKEND_PIDFILE") 2>/dev/null
    rm -f "$BACKEND_PIDFILE"
fi
if [ -f "$FRONTEND_PIDFILE" ]; then
    kill $(cat "$FRONTEND_PIDFILE") 2>/dev/null
    rm -f "$FRONTEND_PIDFILE"
fi
pkill -f "spec-interpreter.*python" 2>/dev/null
pkill -f "spec-interpreter.*vite" 2>/dev/null

sleep 2

# Start backend
echo "Starting backend on port 8000..."
cd "$PROJECT_DIR/backend"
source venv/bin/activate
python main.py > "$LOG_DIR/spec-interpreter-backend.log" 2>&1 &
BACKEND_PID=$!
echo $BACKEND_PID > "$BACKEND_PIDFILE"
echo "Backend PID: $BACKEND_PID"

# Wait for backend to be ready
sleep 3

# Check if backend started
if ! kill -0 $BACKEND_PID 2>/dev/null; then
    echo "ERROR: Backend failed to start"
    exit 1
fi

# Start frontend
echo "Starting frontend on port 5174..."
cd "$PROJECT_DIR/frontend"
npm run dev -- --port 5174 --host 0.0.0.0 > "$LOG_DIR/spec-interpreter-frontend.log" 2>&1 &
FRONTEND_PID=$!
echo $FRONTEND_PID > "$FRONTEND_PIDFILE"
echo "Frontend PID: $FRONTEND_PID"

sleep 2

# Check if frontend started
if ! kill -0 $FRONTEND_PID 2>/dev/null; then
    echo "ERROR: Frontend failed to start"
    exit 1
fi

echo ""
echo "✅ Spec Interpreter started!"
echo "Backend: http://localhost:8000"
echo "Frontend: http://localhost:5174"
echo "Logs: $LOG_DIR/spec-interpreter-*.log"
