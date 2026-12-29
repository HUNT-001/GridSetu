#!/bin/bash
# GridSetu bench dashboard: one-time install on Raspberry Pi 5 (Raspberry Pi OS, 64-bit, with desktop).
#   bash install.sh            install the dashboard and start it at every boot
#   bash install.sh --kiosk    the same, and also open it full-screen on the Pi's monitor at login
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
APP="$HOME/gridsetu_dashboard"

echo "== 1/4  Packages (needs internet once)"
sudo apt update
sudo apt install -y python3-flask python3-serial

echo "== 2/4  Copying the dashboard to $APP"
mkdir -p "$APP/static" "$HOME/gridsetu_logs"
cp "$HERE/dashboard/app.py" "$APP/app.py"
cp "$HERE/dashboard/static/index.html" "$APP/static/index.html"
sudo usermod -aG dialout "$USER"          # permission to open the ESP32's USB serial port

echo "== 3/4  Starting it at every boot (service gridsetu-dashboard)"
sudo tee /etc/systemd/system/gridsetu-dashboard.service > /dev/null <<EOF
[Unit]
Description=GridSetu bench dashboard
After=network.target

[Service]
User=$USER
SupplementaryGroups=dialout
WorkingDirectory=$APP
ExecStart=/usr/bin/python3 $APP/app.py
Environment=PYTHONUNBUFFERED=1
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable --now gridsetu-dashboard

echo "== 4/4  Kiosk (full-screen browser at login)"
if [ "$1" = "--kiosk" ]; then
  BROWSER="$(command -v chromium || command -v chromium-browser || true)"
  if [ -z "$BROWSER" ]; then
    echo "   Chromium not found. Skipping kiosk; open http://localhost:8080 yourself."
  else
    mkdir -p "$HOME/.config/labwc"
    # keep the normal desktop start-up, then add the dashboard
    if [ ! -f "$HOME/.config/labwc/autostart" ] && [ -f /etc/xdg/labwc/autostart ]; then
      cp /etc/xdg/labwc/autostart "$HOME/.config/labwc/autostart"
    fi
    if ! grep -q "localhost:8080" "$HOME/.config/labwc/autostart" 2>/dev/null; then
      echo "sleep 6 && $BROWSER --kiosk --incognito --noerrdialogs --disable-infobars --no-first-run --password-store=basic http://localhost:8080 &" >> "$HOME/.config/labwc/autostart"
    fi
    echo "   Kiosk added. It opens after the next reboot. To leave it: Alt+F4."
  fi
else
  echo "   Skipped (run 'bash install.sh --kiosk' to add it)."
fi

sleep 2
if systemctl is-active --quiet gridsetu-dashboard; then
  echo
  echo "DONE. Dashboard: http://localhost:8080 on the Pi, or http://$(hostname).local:8080 from a laptop on the same network."
  echo "Logs of every run: $HOME/gridsetu_logs"
else
  echo "The service did not start. See: journalctl -u gridsetu-dashboard -n 50"
fi
