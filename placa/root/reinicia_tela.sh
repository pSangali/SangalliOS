#!/bin/sh
# Reinicia a tela do SangalliOS: TERM no python (nunca HUP/KILL nele), espera o
# wrapper sair e derruba o shell de login da tty1 para o getty refazer o autologin.
# Se o app nao voltar em 40 s, derruba de novo o -bash da tty1 (as vezes o HUP e ignorado).
PY=$(ps -eo pid,args | grep "lsa.py /tmp/lsa-acao" | grep -v grep | awk '{print $1}')
if [ -n "$PY" ]; then
  WR=$(awk '{print $4}' /proc/$PY/stat)
  SH=$(awk '{print $4}' /proc/$WR/stat)
  kill -TERM $PY
  i=0; while [ -d /proc/$WR ] && [ $i -lt 15 ]; do sleep 1; i=$((i+1)); done
  kill -HUP $SH 2>/dev/null
fi
i=0
while [ $i -lt 40 ]; do
  sleep 1; i=$((i+1))
  ps -eo args | grep -q "^python /usr/local/bin/lsa.py /tmp/lsa-acao" && break
done
if ! ps -eo args | grep -q "^python /usr/local/bin/lsa.py /tmp/lsa-acao"; then
  SH=$(ps -eo pid,tty,args | awk '$2=="tty1" && $3=="-bash" {print $1}')
  echo "app nao voltou; derrubando o login da tty1 ($SH)"
  [ -n "$SH" ] && kill -HUP $SH && sleep 3
  [ -n "$SH" ] && [ -d /proc/$SH ] && kill -KILL $SH
  sleep 30
fi
ps -eo pid,args | grep "lsa.py /tmp/lsa-acao" | grep -v grep
