#!/bin/sh
# Gera a imagem do cartao SD do SangalliOS a partir de uma placa funcionando (roda NA placa).
#
#   sh gera_imagem.sh /caminho/do/repo-na-placa  [pasta de saida]
#
# Resultado: $SAIDA/sangallios-sd.img (crua, 1,5 GB, esparsa). Para comprimir:
#   - na placa (lento, ~20 min):  gzip -6 sangallios-sd.img
#   - no PC (rapido): mande crua com  python envia_imagem.py  (veja ferramentas/recebe_imagem.py)
#
# A copia sai "limpa": senha do Wi-Fi, chaves SSH (geradas no 1o boot), historico, logs,
# caches pessoais e backups NEM SAO COPIADOS (copiar e apagar deixaria restos nos blocos
# livres). O codigo, a config e as imagens vem do repositorio.
set -e
REPO=${1:?uso: gera_imagem.sh pasta-do-repo [saida]}
SAIDA=${2:-/root/imagem}
TAM_MB=1536                     # tamanho da imagem (o cartao pode ser maior)
P1_INI=2048; P1_FIM=133119      # particao 1: FAT 64 MB (kernel p/ Superboot + instalador da NAND)
P2_INI=133120                   # particao 2: ext3 com o Debian

mkdir -p $SAIDA
IMG=$SAIDA/sangallios-sd.img
rm -f $IMG $IMG.gz
echo "== $(date +%T) imagem esparsa de $TAM_MB MB"
dd if=/dev/zero of=$IMG bs=1M count=0 seek=$TAM_MB 2>/dev/null
SETORES=$((TAM_MB * 2048))
sfdisk --force -uS $IMG >/dev/null 2>&1 <<EOF
$P1_INI,$((P1_FIM - P1_INI + 1)),c
$P2_INI,$((SETORES - P2_INI)),83
EOF

L1=$(losetup -f); losetup -o $((P1_INI * 512)) --sizelimit $(((P1_FIM - P1_INI + 1) * 512)) $L1 $IMG
L2=$(losetup -f); losetup -o $((P2_INI * 512)) $L2 $IMG
limpa() { umount /run/shm/i1 /run/shm/i2 /run/shm/raiz 2>/dev/null; losetup -d $L1 2>/dev/null; losetup -d $L2 2>/dev/null; true; }
trap limpa EXIT

echo "== $(date +%T) formatando"
/bin/busybox-static mkfs.vfat -n SANGALLIOS $L1 >/dev/null
mkfs.ext3 -q -I 256 -L sangallios $L2
mkdir -p /run/shm/i1 /run/shm/i2 /run/shm/raiz
mount $L1 /run/shm/i1
mount -t ext3 $L2 /run/shm/i2

echo "== $(date +%T) particao 1 (FAT)"
P1=/run/shm/p1-atual; mkdir -p $P1
mount -o ro /dev/mmcblk0p1 $P1
cp -r $P1/images /run/shm/i1/
umount $P1
cp $REPO/nand/linuxrc $REPO/nand/instalar-nand.sh $REPO/nand/LEIA-ME.txt /run/shm/i1/

echo "== $(date +%T) copiando o sistema"
mount --bind / /run/shm/raiz
cd /run/shm/raiz
tar cf - --numeric-owner \
  --exclude=./proc/* --exclude=./sys/* --exclude=./tmp/* --exclude=./run/* --exclude=./mnt/nand/* \
  --exclude=./root/imagem --exclude=./root/sangallios-repo --exclude='./root/backup-*' \
  --exclude=./root/.ssh --exclude=./root/.config/pulse --exclude=./root/wifi \
  --exclude=./root/.bash_history --exclude=./root/.python_history --exclude=./root/.wget-hsts \
  --exclude='./etc/ssh/ssh_host_*' --exclude=./etc/wpa_supplicant/wpa_supplicant.conf \
  --exclude=./etc/sangallios.conf --exclude=./etc/lsa-tema --exclude='./etc/*.bak-*' \
  --exclude='./etc/network/*.bak-*' \
  --exclude=./var/log/* --exclude='./var/lib/dhcp/*.leases' --exclude=./var/lib/dbus/machine-id \
  --exclude=./var/lib/apt/lists/* --exclude='./var/cache/apt/*.bin' --exclude='./var/cache/apt/archives/*.deb' \
  --exclude='./var/cache/lsa/*.json' --exclude='./var/cache/lsa/*.rgb' --exclude='./var/cache/lsa/*.rgba' \
  --exclude='./var/cache/lsa/*.npy' \
  --exclude=./usr/local/bin/* --exclude=./usr/local/sbin/* --exclude=./usr/local/share/lsa/* \
  . | (cd /run/shm/i2 && tar xpf -)
cd /

echo "== $(date +%T) arquivos do repositorio e padroes"
R=/run/shm/i2
cp -a $REPO/placa/usr/local/bin/. $R/usr/local/bin/
cp -a $REPO/placa/usr/local/sbin/. $R/usr/local/sbin/
cp -a $REPO/placa/usr/local/share/lsa/. $R/usr/local/share/lsa/
chmod 755 $R/usr/local/sbin/* $R/usr/local/bin/lsa
cp $REPO/placa/etc/sangallios.conf $R/etc/sangallios.conf
echo verde > $R/etc/lsa-tema
printf 'ctrl_interface=/var/run/wpa_supplicant\nupdate_config=1\n' > $R/etc/wpa_supplicant/wpa_supplicant.conf
chmod 600 $R/etc/wpa_supplicant/wpa_supplicant.conf
# /var/log vazio, com o que o sistema espera encontrar
mkdir -p $R/var/log/apt $R/var/log/fsck
for f in wtmp lastlog; do : > $R/var/log/$f; chown root:utmp $R/var/log/$f; chmod 664 $R/var/log/$f; done
: > $R/var/log/btmp; chown root:utmp $R/var/log/btmp; chmod 660 $R/var/log/btmp
: > $R/var/log/faillog
sync
df -h $R | tail -1

umount /run/shm/i1 /run/shm/i2 /run/shm/raiz
losetup -d $L1; losetup -d $L2
trap - EXIT
ls -la $IMG
echo "== $(date +%T) PRONTO"
