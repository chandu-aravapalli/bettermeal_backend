#!/usr/bin/env python3
"""
Startup script for Celery workers and beat scheduler
"""

import os
import sys
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Add the current directory to Python path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from tasks import celery_app

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Start Celery workers or beat scheduler")
    parser.add_argument("--worker", action="store_true", help="Start Celery worker")
    parser.add_argument("--beat", action="store_true", help="Start Celery beat scheduler")
    parser.add_argument("--loglevel", default="info", help="Log level (debug, info, warning, error)")
    
    args = parser.parse_args()
    
    if args.worker:
        print("Starting Celery worker...")
        celery_app.worker_main([
            "worker",
            "--loglevel=" + args.loglevel,
            "--concurrency=1"
        ])
    elif args.beat:
        print("Starting Celery beat scheduler...")
        celery_app.start([
            "beat",
            "--loglevel=" + args.loglevel
        ])
    else:
        print("Please specify --worker or --beat")
        sys.exit(1) 