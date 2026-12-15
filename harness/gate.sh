# gate.sh: wait until the host has room for one more run: fewer than WVA_MAXRUNS (10) agent runs active across all
# ladders, 1-min load < WVA_MAXLOAD (40, a runaway guard only: CPU-capped tasks inflate load), >= WVA_MINMEM_GB (4) GB available. Shared by L0-L2 and L3 run scripts.
# A random 0-60 s jitter plus a re-check after 45 s keeps waiting drivers from starting together on a short load dip.
gate(){ local ml=${WVA_MAXLOAD:-40} mm=${WVA_MINMEM_GB:-4} mr=${WVA_MAXRUNS:-12}
  sleep $((RANDOM % 60))
  ok(){ l=$(cut -d' ' -f1 /proc/loadavg); m=$(awk '/MemAvailable/{print int($2/1048576)}' /proc/meminfo)
    n=$(ls /sys/fs/cgroup/system.slice | grep -cE '^wva3?-.*-[0-9]+\.service$')
    awk -v l=$l -v ml=$ml 'BEGIN{exit !(l<ml)}' && [ $m -ge $mm ] && [ $n -lt $mr ]; }
  while :; do
    ok && { sleep $((30 + RANDOM % 30)); ok && return 0; }
    sleep 30
  done; }
