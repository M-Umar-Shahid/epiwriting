#!/bin/bash

set -e

# Check if Python virtual environment exists
if [ ! -d "venv" ]; then
    echo "Creating Python virtual environment..."
    python3 -m venv venv
fi

# Activate the virtual environment
echo "Activating virtual environment..."
source venv/bin/activate

# Install Python dependencies
echo "Installing Python dependencies..."
pip install -r requirements.txt

# Install pnpm if not already installed
if ! command -v pnpm &> /dev/null; then
    echo "Installing pnpm..."
    npm install -g pnpm
fi

# Navigate to frontend folder
echo "Setting up frontend dependencies..."
cd ./frontend

# Install dependencies
pnpm install

# Check if --dev flag is passed
if [ "$1" == "--dev" ]; then
    echo "Running in development mode..."
    pnpm run dev &
    FRONTEND_PID=$!
else
    echo "Building frontend..."
    pnpm run build
fi

# Move back to project root
cd ..

# Start Chainlit backend
if [ "$1" == "--dev" ]; then
    echo "Starting Chainlit backend in development mode..."
    chainlit run app.py -w &
    BACKEND_PID=$!
    
    # Function to cleanup background processes
    cleanup() {
        echo "Shutting down services..."
        if [ ! -z "$FRONTEND_PID" ]; then
            kill $FRONTEND_PID 2>/dev/null || true
        fi
        if [ ! -z "$BACKEND_PID" ]; then
            kill $BACKEND_PID 2>/dev/null || true
        fi
        exit 0
    }
    
    # Set up signal handlers for cleanup
    trap cleanup SIGINT SIGTERM
    
    echo "Development servers started!"
    echo "Frontend: http://localhost:5173 (if running)"
    echo "Backend: http://localhost:8000"
    echo "Press Ctrl+C to stop all services"
    
    # Wait for background processes
    wait
else
    echo "Starting Chainlit backend..."
    chainlit run app.py
fi

echo "Setup complete!"
