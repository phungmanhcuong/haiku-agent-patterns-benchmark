#!/bin/bash
# driver.sh <effort> <arm> <slots>   (as root; one unit per effort x arm: wva3-<effort>-<arm>)
# Jobs: every L3 rung x runs 1..3, run 1 of all rungs first. Each run waits for host room (gate.sh) before it starts.
# Then reruns NO-RESULT/SCORER-ERROR runs (up to 3 more passes, 20 min apart). Last line: WVA3 DONE.
E=$1; A=$2; P=$3; B=$WVA_L3; T=$B/tools; D=$B/effort-$E; AD=$D/arm-$A
case $E in low) PORT=8821;; high) PORT=8822;; max) PORT=8823;; esac
mkdir -p $D/proxy $AD; chown $RUN_USER:$RUN_USER $D/proxy; echo $$ > $AD/driver.pid
( flock 9; systemctl is-active -q wva3-proxy-$E || { systemd-run --unit=wva3-proxy-$E --collect -p User=$RUN_USER \
  -p StandardOutput=append:$D/proxy/proxy.log -p StandardError=append:$D/proxy/proxy.log \
  /usr/bin/python3 $T/recproxy.py $PORT $D/proxy; sleep 2; } ) 9>$D/proxy.lock
J=$AD/jobs.txt; : > $J
for k in 1 2 3; do for f in $(ls $B/ladder/rungs); do echo "L3 $f $A $k" >> $J; done; done
echo "== start $E/$A $(TZ=Asia/Singapore date '+%F %T') jobs=$(wc -l < $J) slots=$P"
for pass in 1 2 3 4; do
  todo=$AD/todo.$pass; : > $todo
  while read -r L F A2 K; do
    R=${F%%-*}; grep -qE '"status": "(PASS|FAIL)"' $AD/$R/run$K/result.json 2>/dev/null || echo "$L $F $A2 $K" >> $todo
  done < $J
  n=$(wc -l < $todo); echo "== pass $pass: $n runs to do $(TZ=Asia/Singapore date '+%F %T')"
  [ $n -eq 0 ] && break
  [ $pass -gt 1 ] && sleep 1200
  xargs -P $P -L 1 $T/run_one.sh $E < $todo
done
echo "WVA3 DONE $E/$A $(TZ=Asia/Singapore date '+%F %T')"
