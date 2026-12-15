#!/usr/bin/perl
# Simula toques na tela do SangalliOS (escreve pacotes PS/2 no FIFO /dev/toque-mouse,
# o mesmo que o servico "toque" usa). Bom para testar a tela por SSH.
#   perl toca.pl X Y              toca no ponto (X,Y) da tela 480x272
#   perl toca.pl X0 Y0 X1 Y1      arrasta de (X0,Y0) ate (X1,Y1)  (trocar de pagina)
use strict; use warnings;
sub usleep { select(undef, undef, undef, $_[0] / 1e6) }
open(my $o, '>', '/dev/toque-mouse') or die "toque-mouse: $!";
select((select($o), $| = 1)[0]);
my $botao = 0;
sub envia {
  my ($dx, $dy) = @_;
  do {
    my $mx = $dx > 100 ? 100 : ($dx < -100 ? -100 : $dx);
    my $my = $dy > 100 ? 100 : ($dy < -100 ? -100 : $dy);
    $dx -= $mx; $dy -= $my; my $py = -$my;
    my $b0 = 0x08 | $botao | ($mx < 0 ? 0x10 : 0) | ($py < 0 ? 0x20 : 0);
    syswrite($o, pack('CCC', $b0, $mx & 0xff, $py & 0xff));
  } while ($dx || $dy);
}
my @a = @ARGV;
die "uso: toca.pl X Y  |  toca.pl X0 Y0 X1 Y1\n" unless @a == 2 || @a == 4;
envia(-2000, -2000); usleep(30000);          # canto de cima a esquerda
envia($a[0], $a[1]); usleep(30000);
$botao = 1; envia(0, 0); usleep(60000);
if (@a == 4) {
  my ($dx, $dy) = ($a[2] - $a[0], $a[3] - $a[1]);
  for (1 .. 10) { envia(int($dx / 10), int($dy / 10)); usleep(25000); }
}
$botao = 0; envia(0, 0);
