#!/usr/bin/env bash

# This script tells Render how to launch the Uvicorn server

# 1. Run the database setup script (optional, usually done via separate job)
# You may run your initial db.py script if the database is brand new.

# 2. Start the Uvicorn server
# $PORT is automatically provided by the Render environment
exec uvicorn api:app --host 0.0.0.0 --port $PORT