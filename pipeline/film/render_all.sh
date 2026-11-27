#!/bin/bash
cd /home/claude/film
TOTAL=18049; STEP=1500
i=0
for ((s=0; s<TOTAL; s+=STEP)); do
  e=$((s+STEP-1)); [ $e -ge $TOTAL ] && e=$((TOTAL-1))
  out=$(printf "out/chunks/c%02d.mp4" $i)
  if [ ! -f "$out" ]; then
    npx remotion render build Main "$out.tmp.mp4" --frames=$s-$e --concurrency=2 --crf=16 --log=error > /dev/null 2>&1 && mv "$out.tmp.mp4" "$out"
    echo "$(date +%T) done $out ($s-$e)" >> out/chunks/log.txt
  fi
  i=$((i+1))
done
echo ALLDONE >> out/chunks/log.txt
