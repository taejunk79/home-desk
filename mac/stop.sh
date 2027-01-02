#!/bin/bash
# Home Desk 서버를 끈다. 5077번에서 server.py를 돌리는 것만 멈춘다.
n=0
for pid in $(/usr/sbin/lsof -ti "tcp:${HOMEDESK_PORT:-5077}" -sTCP:LISTEN 2>/dev/null); do
  if /bin/ps -o command= -p "$pid" | grep -q 'server\.py'; then
    kill "$pid" && n=1
    for _ in 1 2 3 4 5 6 7 8 9 10; do kill -0 "$pid" 2>/dev/null || break; sleep .3; done
  fi
done
[ "$n" = 1 ] && echo "  Home Desk를 껐습니다." || echo "  실행 중인 Home Desk가 없습니다."
