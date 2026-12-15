#!/bin/sh
# Instala o "linuxrc" do SangalliOS na NAND da Mini6410.
# Rode NO LINUX DE FABRICA da placa (telnet ou cabo serial), com o cartao do SangalliOS
# colocado. O Linux de fabrica monta a 1a particao do cartao em /sdcard, entao:
#
#     sh /sdcard/instalar-nand.sh
#
# Depois disso a placa liga pelo cartao sempre que ele estiver colocado; sem o cartao,
# liga o sistema de fabrica normal. Para desfazer:  sh /sdcard/instalar-nand.sh desfazer
set -e
D=$(cd "$(dirname "$0")" && pwd)

if [ "$1" = desfazer ]; then
	[ -e /linuxrc.fabrica ] || [ -L /linuxrc.fabrica ] || { echo "nao achei /linuxrc.fabrica"; exit 1; }
	rm -f /linuxrc
	mv /linuxrc.fabrica /linuxrc
	sync
	echo "Pronto: o /linuxrc de fabrica voltou. Reinicie a placa."
	exit 0
fi

[ -f "$D/linuxrc" ] || { echo "nao achei $D/linuxrc"; exit 1; }
if [ ! -e /linuxrc ] && [ ! -L /linuxrc ]; then
	echo "Este nao parece o Linux de fabrica da Mini6410 (sem /linuxrc). Nada feito."
	exit 1
fi
if grep -q SangalliOS /linuxrc 2>/dev/null; then
	echo "O linuxrc do SangalliOS ja esta instalado; atualizando."
else
	# o original e um link para bin/busybox: guarda como esta
	mv /linuxrc /linuxrc.fabrica
fi
cp "$D/linuxrc" /linuxrc.novo
chmod 755 /linuxrc.novo
mv /linuxrc.novo /linuxrc
sync
echo "Pronto! Reinicie a placa (com o cartao colocado) e o SangalliOS vai ligar."
echo "Sem o cartao, ela liga o sistema de fabrica como antes."
