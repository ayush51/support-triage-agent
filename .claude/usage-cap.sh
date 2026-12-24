#!/bin/bash
# Usage cap for this project. Modes: status (status line), prompt, tool (hooks).
# The status line is the only place Claude Code exposes rate_limits, so it saves
# them to usage.json and the hooks read that file.
CAP=${USAGE_CAP:-50}
STATE="$(cd "$(dirname "$0")" && pwd)/usage.json"

# Prints the reset time (epoch seconds) if capped, nothing otherwise.
capped_until() {
  [ -f "$STATE" ] || return 0   # no data yet: allow
  jq -r --argjson cap "$CAP" --argjson now "$(date +%s)" \
    'select(.used_percentage >= $cap and .resets_at > $now) | .resets_at | floor' "$STATE"
}

clock() { date -r "$1" '+%H:%M'; }

case "$1" in
  status)
    new=$(jq -c '.rate_limits.five_hour
      | select(.used_percentage != null and .resets_at != null)
      | {used_percentage, resets_at}')
    if [ -n "$new" ]; then
      # Several sessions share one account. An idle one holds old numbers, so keep
      # the newest window, and the highest percentage within it.
      old=$(cat "$STATE" 2>/dev/null)
      jq -cn --argjson new "$new" --argjson old "${old:-null}" \
        '[$old, $new] | map(select(. != null)) | max_by([.resets_at, .used_percentage])' \
        > "$STATE.$$" && mv "$STATE.$$" "$STATE"
    fi
    if [ -f "$STATE" ]; then
      read -r pct reset < <(jq -r '"\(.used_percentage | floor) \(.resets_at | floor)"' "$STATE")
      if [ "$reset" -gt "$(date +%s)" ]; then
        echo "5h usage ${pct}% (cap ${CAP}%), resets $(clock "$reset")"
      else
        echo "5h window reset, waiting for new usage data"
      fi
    else
      echo "5h usage unknown: cap not active yet"
    fi
    ;;
  prompt)
    until=$(capped_until)
    if [ -n "$until" ]; then
      echo "Usage cap: 5-hour limit is at ${CAP}% or more. Send this again after $(clock "$until")." >&2
      exit 2
    fi
    ;;
  tool)
    # Hold the call until the window resets. Nothing is sent to the model meanwhile.
    while until=$(capped_until); [ -n "$until" ]; do sleep 5; done
    ;;
esac
exit 0
