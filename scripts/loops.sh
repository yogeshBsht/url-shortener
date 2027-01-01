post_loop() {  # usage: post_loop <logfile>
  while true; do
    rm -f /tmp/hdr_post
    ts=$(date -u +%FT%TZ)
    out=$(curl -s -o /dev/null -D /tmp/hdr_post -m 90 -w "%{http_code} %{time_total}s" \
      -X POST "http://$ALB_DNS/api/shorten" -H "Content-Type: application/json" \
      -d "{\"url\":\"https://example.com/?r=$RANDOM$RANDOM\"}")
    srv=$(grep -i '^server:' /tmp/hdr_post 2>/dev/null | tr -d '\r')
    echo "$ts POST $out ${srv:-no-server-header}"
    sleep 1
  done | tee "$1"
}
get_loop() {   # usage: get_loop <logfile>
  while true; do
    rm -f /tmp/hdr_get
    ts=$(date -u +%FT%TZ)
    out=$(curl -s -o /dev/null -D /tmp/hdr_get -m 90 -w "%{http_code} %{time_total}s" "http://$ALB_DNS/api/$CODE")
    srv=$(grep -i '^server:' /tmp/hdr_get 2>/dev/null | tr -d '\r')
    echo "$ts GET $out ${srv:-no-server-header}"
    sleep 1
  done | tee "$1"
}