#!/bin/sh
# Start the agent with the real tracker instead of the practice one.
cd "$(dirname "$0")" || exit 1
export DATABASE_URL="dbname=job_search"
export READER_DATABASE_URL="dbname=job_search user=agent_reader"
exec .venv/bin/python agent.py
