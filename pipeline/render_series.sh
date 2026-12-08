#!/bin/bash
# Render looks for the given takes of a series: [LOOKS="I J K"] render_series.sh raw/<series> exports/<series> take1 [take2 ...]
# Default looks A-H. Mirrored looks (B D F H J L N P) swap the speaker and list sides.
D=$1; O=$2; shift 2; mkdir -p "$O"
for t in "$@"; do
  f=$(python3 -c "import json;print(json.load(open('$D/takes.json'))['$t']['file'])")
  sd=$(python3 -c "import json;print(json.load(open('$D/takes.json'))['$t']['side'])")
  for L in ${LOOKS:-A B C D E F G H}; do
    out="$O/$(basename "$D")_${t}_$L.mp4"
    [ -s "$out" ] && continue
    case $L in B|D|F|H|J|L|N|P) s2=$([ "$sd" = left ] && echo right || echo left); m=--mirror;; *) s2=$sd; m=;; esac
    python3 pipeline/make_list_reel.py "$D/series.json" "$D/$f" "$out" --look $L --side "$s2" $m > "${out%.mp4}.json" || { echo "FAIL $t $L"; rm -f "$out"; }
  done
done
echo DONE
