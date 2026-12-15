#!/bin/sh
# Gera a imagem do cartao SD do SangalliOS a partir de uma placa funcionando (roda NA placa).
# Resultado: $SAIDA/sangallios-sd.img.gz  (grave com o balenaEtcher ou o Raspberry Pi Imager)
#
#   sh gera_imagem.sh /caminho/do/repo-na-placa  [pasta de saida]
#
# A copia sai "limpa": sem senha do Wi-Fi, sem chaves SSH (sao geradas no 1o boot), sem
# historico, logs, caches pessoais e backups; config e tema voltam ao padrao.
set -e
REPO=${1:?uso: gera_imagem.sh pasta-do-repo [saida]}
SAIDA=${2:-/root/imagem}
TAM_MB=1536                     # tamanho da imagem (o cartao pode ser maior)
P1_INI=2048; P1_FIM=133119      # particao 1: FAT 64 MB (kernel p/ Superboot + instalador da NAND)
P2_INI=133120                   # particao 2: ext3 com o Debian

mkdir -p $SAIDA
IMG=$SAIDA/sangallios-sd.img
rm -f $IMG $IMG.gz
echo "== imagem esparsa de $TAM_MB MB"
dd if=/dev/zero of=$IMG bs=1M count=0 seek=$TAM_MB 2>/dev/null
SETORES=$((TAM_MB * 2048))
sfdisk --force -uS $IMG >/dev/null <<EOF
$P1_INI,$((P1_FIM - P1_INI + 1)),c
$P2_INI,$((SETORES - P2_INI)),83
EOF

L1=$(losetup -f); losetup -o $((P1_INI * 512)) --sizelimit $(((P1_FIM - P1_INI + 1) * 512)) $L1 $IMG
L2=$(losetup -f); losetup -o $((P2_INI * 512)) $L2 $IMG
limpa() { umount /run/shm/i1 /run/shm/i2 /run/shm/raiz 2>/dev/null; losetup -d $L1 2>/dev/null; losetup -d $L2 2>/dev/null; true; }
trap limpa EXIT

echo "== formatando"
/bin/busybox-static mkfs.vfat -n SANGALLIOS $L1 >/dev/null
mkfs.ext3 -q -I 256 -L sangallios $L2
mkdir -p /run/shm/i1 /run/shm/i2 /run/shm/raiz
mount $L1 /run/shm/i1
mount -t ext3 $L2 /run/shm/i2

echo "== particao 1 (FAT)"
P1=/run/shm/p1-atual; mkdir -p $P1
mount -o ro /dev/mmcblk0p1 $P1
cp -r $P1/images /run/shm/i1/
umount $P1
cp $REPO/nand/linuxrc $REPO/nand/instalar-nand.sh /run/shm/i1/
cp $REPO/nand/LEIA-ME.txt /run/shm/i1/ 2>/dev/null || true

echo "== copiando o sistema (demora uns minutos)"
mount --bind / /run/shm/raiz
cd /run/shm/raiz
tar cf - --numeric-owner \
  --exclude=./proc/* --exclude=./sys/* --exclude=./tmp/* --exclude=./run/* --exclude=./mnt/nand/* \
  --exclude=./root/imagem --exclude=./root/imagem/* --exclude=./root/sangallios-repo \
  --exclude=./var/lib/apt/lists/* --exclude=./var/cache/apt/*.bin --exclude=./var/cache/apt/archives/*.deb \
  --exclude='./usr/local/bin/*.bak-*' --exclude='./usr/local/sbin/*.bak-*' \
  --exclude=./usr/local/bin/lsa.py.novoc --exclude=./usr/local/sbin/lsa-spotifyc \
  . | (cd /run/shm/i2 && tar xpf -)
cd /

echo "== limpando dados pessoais"
R=/run/shm/i2
rm -f $R/etc/ssh/ssh_host_*                        # init-sd gera novas no 1o boot
rm -rf $R/root/.ssh $R/root/.config/pulse $R/root/.bash_history $R/root/.python_history $R/root/.wget-hsts $R/root/wifi
rm -f $R/var/lib/dhcp/*.leases $R/var/lib/dbus/machine-id
find $R/var/log -type f -exec sh -c ': > "$1"' _ {} \;
find $R/var/log -name '*.gz' -delete; find $R/var/log -name '*.[0-9]' -delete
rm -f $R/var/cache/lsa/*.json $R/var/cache/lsa/*.rgb $R/var/cache/lsa/*.rgba $R/var/cache/lsa/*.npy
cat > $R/etc/wpa_supplicant/wpa_supplicant.conf <<EOF
ctrl_interface=/var/run/wpa_supplicant
update_config=1
EOF
chmod 600 $R/etc/wpa_supplicant/wpa_supplicant.conf
cp $REPO/placa/etc/sangallios.conf $R/etc/sangallios.conf
echo verde > $R/etc/lsa-tema
# codigo igual ao do repositorio
cp $REPO/placa/usr/local/bin/* $R/usr/local/bin/
cp $REPO/placa/usr/local/sbin/* $R/usr/local/sbin/
chmod 755 $R/usr/local/sbin/* $R/usr/local/bin/lsa
sync
# zera o espaco livre: o que foi apagado acima (chaves, logs) ainda estaria nos blocos livres
dd if=/dev/zero of=$R/.zeros bs=1M 2>/dev/null || true
rm -f $R/.zeros
sync
df -h $R | tail -1

umount /run/shm/i1 /run/shm/i2 /run/shm/raiz
losetup -d $L1; losetup -d $L2
trap - EXIT

echo "== comprimindo"
gzip -6 $IMG
ls -la $IMG.gz
md5sum $IMG.gz
