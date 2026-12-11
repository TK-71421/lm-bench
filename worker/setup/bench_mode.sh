#!/usr/bin/env bash
# Frees RAM for benchmarking by pausing the CSE 330 apps on this instance
# (Apache/PHP, MariaDB, and the two Node apps), and brings them back afterwards.
#
# Usage: bash bench_mode.sh on       # pause apps (asks for your sudo password)
#        bash bench_mode.sh off      # restart apps
#        bash bench_mode.sh status
#
# The services are still enabled at boot, so a reboot also brings them back.
set -euo pipefail

SERVICES=(httpd php-fpm mariadb)
# "<working dir>:<script>" for each Node app that was started by hand.
NODE_APPS=("$HOME/module5:app.js" "$HOME/module5/chat:chat-server.js")

node_pattern() { printf '^node %s$' "${1//./\\.}"; }

status() {
  for s in "${SERVICES[@]}"; do printf '%-12s %s\n' "$s" "$(systemctl is-active "$s" || true)"; done
  for app in "${NODE_APPS[@]}"; do
    js="${app##*:}"
    if pgrep -u "$USER" -f "$(node_pattern "$js")" >/dev/null; then state=running; else state=stopped; fi
    printf '%-12s %s\n' "node $js" "$state"
  done
  free -m | awk 'NR==1 || /^Mem/'
}

case "${1:-status}" in
  on)
    sudo systemctl stop "${SERVICES[@]}"
    for app in "${NODE_APPS[@]}"; do
      js="${app##*:}"
      pkill -u "$USER" -f "$(node_pattern "$js")" && echo "stopped node $js" || echo "node $js was not running"
    done
    sleep 1
    status
    ;;
  off)
    sudo systemctl start "${SERVICES[@]}"
    for app in "${NODE_APPS[@]}"; do
      dir="${app%%:*}"; js="${app##*:}"
      if pgrep -u "$USER" -f "$(node_pattern "$js")" >/dev/null; then
        echo "node $js already running"
      else
        # Output goes to a log file next to the app instead of a terminal.
        (cd "$dir" && nohup node "$js" >> "$dir/${js%.js}.log" 2>&1 &)
        echo "started node $js (log: $dir/${js%.js}.log)"
      fi
    done
    sleep 1
    status
    ;;
  status) status ;;
  *) echo "usage: $0 on|off|status" >&2; exit 2 ;;
esac
