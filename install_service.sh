#!/bin/bash
set -e
cd "$(dirname "$0")"
BOT_DIR="$(pwd)"

if [ "$EUID" -ne 0 ]; then
    echo "Run as root: sudo ./install_service.sh"
    exit 1
fi

echo "Configuring systemd service for candy-donate-bot"
echo "Directory: $BOT_DIR"

if [ ! -f ".env" ]; then
    cp .env.example .env
    echo "Created .env from .env.example. Fill in BOT_TOKEN and DB credentials, then re-run."
    exit 1
fi

if grep -q "YOUR_TELEGRAM_BOT_TOKEN_HERE" .env; then
    echo "BOT_TOKEN is not configured in .env."
    exit 1
fi

if [ ! -d "venv" ]; then
    python3 -m venv venv
fi

./venv/bin/pip install -r requirements.txt --quiet

ACTUAL_USER="${SUDO_USER:-root}"
SERVICE_FILE="/etc/systemd/system/candy-donate-bot.service"

cat <<EOF > "$SERVICE_FILE"
[Unit]
Description=Telegram Donate Bot
After=network.target mariadb.service mysql.service

[Service]
Type=simple
User=$ACTUAL_USER
WorkingDirectory=$BOT_DIR
ExecStart=$BOT_DIR/venv/bin/python main.py
Restart=always
RestartSec=5
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable candy-donate-bot
systemctl restart candy-donate-bot

echo "Service installed and started."
echo "Status: systemctl status candy-donate-bot"
echo "Logs:   journalctl -u candy-donate-bot -f"
