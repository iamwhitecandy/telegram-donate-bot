#!/bin/bash
set -e
cd "$(dirname "$0")"

if [ ! -f ".env" ]; then
    cp .env.example .env
    echo "Created .env from .env.example. Fill in BOT_TOKEN and DB credentials, then re-run ./run.sh."
    exit 0
fi

if grep -q "YOUR_TELEGRAM_BOT_TOKEN_HERE" .env || grep -q "^BOT_TOKEN=$" .env; then
    echo "BOT_TOKEN is not set in .env."
    exit 1
fi

if [ ! -d "venv" ]; then
    python3 -m venv venv
fi

./venv/bin/pip install -r requirements.txt --quiet
exec ./venv/bin/python main.py
