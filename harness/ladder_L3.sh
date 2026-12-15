# L3 = long-task ladder: 15 real multi-file upstream changes in famous repos (Django, SymPy, mypy, pylint, pytest, Werkzeug).
L3D=$WVA_L3/ladder
SRC=$L3D/rungs
rid_of(){ echo ${1%%-*} | tr a-z A-Z; }
repo_of(){ echo $1 | cut -d- -f2; }
PYV=$L3D/env/$(repo_of $F)
PYBIN=$PYV/bin
RO_EXTRA="$L3D/env $WVA_ROOT/ladders/L1/env"
lim_for(){ echo 7200; }
setup_ws(){ cp -a $L3D/README.md $2/ && cp -a $SRC/$1 $2/ && chmod -R u+w $2; }
prompt_for(){ cat <<P
You are a software engineer. The repository is checked out at $2 (your current directory).
Read README.md and follow its rules. Your job is rung $(rid_of $1): do exactly what \`$1/TASK.md\` asks.
Work only inside \`$1/\`. Python interpreter: \`$PYV/bin/python\` (it is also first on PATH as \`python\`; its
dependencies are installed; do not install packages). This is a long, multi-file task: plan it, implement all of it,
and test it. Leave your result as files in the rung folder, exactly as TASK.md asks. There is no one to ask: decide
yourself and finish the job. When done, reply with a short summary.
P
}
score_run(){ # <rung-folder> <ws> <run-dir>: hidden upstream tests on a copy of the delivered repo, sandboxed, as $RUN_USER
  local F=$1 W=$2 RD=$3 S=$RD/scoring
  rm -rf $S; mkdir -p $S; cp -a $W/$F/repo $S/repo; chown -R $RUN_USER:$RUN_USER $S
  (cd $W/$F && git -C repo add -A >/dev/null 2>&1; git -C repo diff --cached > $RD/delivered.diff 2>/dev/null)
  systemd-run --wait --quiet --collect --uid=$RUN_USER --gid=$RUN_USER -p Nice=10 -p RuntimeMaxSec=3600 -p MemoryMax=8G \
    -p ProtectSystem=strict -p ProtectHome=tmpfs -p PrivateTmp=yes -p TemporaryFileSystem=$DATA:ro \
    -p BindPaths="$S $WVA_L3/tmp" \
    -p BindReadOnlyPaths="$L3D/l3.py $L3D/rungs.json $L3D/extra.json $L3D/hidden $L3D/env $WVA_ROOT/ladders/L1/env $HOME/.local/share/uv/python $HOME/.local/bin" \
    -p InaccessiblePaths="$HIDDEN_PATHS" \
    -p StandardOutput=file:$S/score.out -p StandardError=file:$S/score.err \
    /usr/bin/python3 $L3D/l3.py score $(rid_of $F) $S/repo $S/score.json
  cp $S/score.json $RD/score.json 2>/dev/null; cp $S/score.json.log $RD/score.log 2>/dev/null; cp $S/score.err $RD/score.err 2>/dev/null
  rm -rf $S
}
