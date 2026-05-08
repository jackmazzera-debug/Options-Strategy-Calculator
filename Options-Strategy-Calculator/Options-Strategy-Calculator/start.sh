#!/bin/bash
cd /home/runner/workspace/client && npx vite build 2>&1
cd /home/runner/workspace && python -m uvicorn server.main:app --host 0.0.0.0 --port 5000 --reload
