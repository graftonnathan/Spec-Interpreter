#!/usr/bin/env python3
"""
Robust startup wrapper for Spec Interpreter backend.
Handles signals, logging, and error recovery.
"""

import sys
import os
import signal
import logging
import traceback
from pathlib import Path

# Set up logging first
log_dir = Path(__file__).parent
log_file = log_dir / "backend.log"

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.FileHandler(log_file, mode='a'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

def signal_handler(signum, frame):
    """Handle shutdown signals gracefully."""
    logger.info(f"Received signal {signum}, shutting down gracefully...")
    sys.exit(0)

# Register signal handlers
signal.signal(signal.SIGTERM, signal_handler)
signal.signal(signal.SIGINT, signal_handler)

def main():
    """Start the backend with error handling."""
    logger.info("=" * 60)
    logger.info("Starting Spec Interpreter Backend")
    logger.info(f"Python: {sys.version}")
    logger.info(f"Working dir: {os.getcwd()}")
    logger.info("=" * 60)
    
    try:
        # Import and start the app
        import uvicorn
        from main import app
        
        logger.info("Uvicorn starting on http://0.0.0.0:8000")
        
        # Run with explicit settings to avoid issues
        uvicorn.run(
            "main:app",
            host="0.0.0.0",
            port=8000,
            reload=False,
            workers=1,
            loop="asyncio",
            log_level="info",
            access_log=True
        )
        
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        logger.error(traceback.format_exc())
        sys.exit(1)

if __name__ == "__main__":
    main()
