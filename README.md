<p align="center">
  <img src="docs/imagens/capa.png" alt="SangalliOS rodando na tela da FriendlyARM Mini6410" width="100%">
</p>

<h1 align="center">SangalliOS</h1>

<p align="center">
  <b>Transforma uma FriendlyARM Mini6410 velha num painel de mesa bonito, com tela de toque.</b><br>
  Clima, Spotify com letra sincronizada, monitor do PC (CPU, GPU, RAM, FPS), botão para ligar o PC,
  atalhos do Windows, Discord, futebol, F1, cotação e notícias. Tudo numa tela de 4,3".
</p>

<p align="center">
  <img alt="Placa" src="https://img.shields.io/badge/placa-FriendlyARM%20Mini6410-2fd48b">
  <img alt="Sistema" src="https://img.shields.io/badge/sistema-Debian%208%20(armel)-a080ff">
  <img alt="Tela" src="https://img.shields.io/badge/tela-480x272%20touch-46a0ff">
  <img alt="Python" src="https://img.shields.io/badge/python-2.7%20%2B%20pygame-ff9637">
</p>

---

## Sumário

- [O que é](#o-que-é)
- [Telas](#telas)
- [O que você precisa](#o-que-você-precisa)
- [Instalação rápida (imagem pronta)](#instalação-rápida-imagem-pronta)
- [Ponte do PC (Spotify, Monitor, Atalhos, Discord)](#ponte-do-pc-spotify-monitor-atalhos-discord)
- [Configuração](#configuração)
- [Como funciona](#como-funciona)
- [Estrutura do repositório](#estrutura-do-repositório)
- [Problemas comuns](#problemas-comuns)
- [Créditos e licenças](#créditos-e-licenças)

---

## O que é

A **Mini6410** é uma placa de desenvolvimento ARM11 (Samsung S3C6410, 533 MHz, 256 MB de RAM) que a
FriendlyARM vendia por volta de 2010, com uma telinha de 4,3" de toque. Ela vem com um Linux 2.6 de fábrica
e o Qtopia, que hoje em dia não serve pra muita coisa.

O **SangalliOS** troca isso por:

- um **Debian 8 completo**, que roda do **cartão SD** (a NAND de fábrica continua intacta: sem o cartão, a placa
  liga o sistema original);
- uma **interface própria em Python + pygame**, feita sob medida para a tela de 480x272, com animações, temas de cor,
  troca de página deslizando o dedo e ícones bonitos;
- **serviços** que buscam dados na internet (clima, futebol, F1, cotação, notícias) e gravam num cache, para a tela
  nunca travar esperando a rede;
- uma **ponte no PC com Windows** (opcional) que manda para a placa a música do Spotify, a capa, a letra,
  os sensores do PC e os atalhos.

## Telas

<table>
  <tr>
    <td align="center"><img src="docs/imagens/inicio-1.png" width="360"><br><sub><b>Início:</b> clima, futebol, F1, cotação, sistema e notícias</sub></td>
    <td align="center"><img src="docs/imagens/inicio-2.png" width="360"><br><sub><b>Spotify:</b> o que está tocando no PC</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/imagens/inicio-3.png" width="360"><br><sub><b>Monitor do PC:</b> uso, temperatura, potência e FPS</sub></td>
    <td align="center"><img src="docs/imagens/inicio-4.png" width="360"><br><sub><b>Ligar o PC</b> pela rede (Wake-on-LAN)</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/imagens/inicio-5.png" width="360"><br><sub><b>Atalhos do PC</b> e <b>Discord</b></sub></td>
    <td align="center"><img src="docs/imagens/app-spotify.png" width="360"><br><sub><b>Spotify em tela cheia</b> com letra sincronizada</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/imagens/app-clima.png" width="360"><br><sub><b>Relógio de mesa</b> com previsão</sub></td>
    <td align="center"><img src="docs/imagens/app-atalhos.png" width="360"><br><sub><b>Atalhos:</b> microfone, saída de som, print, bloquear...</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/imagens/app-monitor.png" width="360"><br><sub><b>Monitor do PC</b> em tela cheia</sub></td>
    <td align="center"><img src="docs/imagens/app-sistema.png" width="360"><br><sub><b>Sistema:</b> rede, memória, cartão, temas de cor, Wi-Fi</sub></td>
  </tr>
</table>

> As imagens acima são capturas reais da tela da placa (o framebuffer), feitas com
> [`ferramentas/captura_tela.py`](ferramentas/captura_tela.py).

### Funções

| Página / app | O que faz | Precisa da ponte do PC? |
|---|---|:---:|
| **Clima** | tempo agora + 3 dias (Open-Meteo), relógio de mesa em tela cheia | não |
| **Futebol** | jogos e placar ao vivo (ESPN), com festa no buzzer a cada gol | não |
| **F1** | próxima corrida, classificação, pilotos | não |
| **Cotação** | dólar, euro, bitcoin (AwesomeAPI) | não |
| **Notícias** | manchetes do g1 / ge (RSS) | não |
| **Sistema** | IP, memória, cartão, temas (verde, azul, roxo, laranja), Wi-Fi, terminal, desligar | não |
| **Spotify** | música, capa, letra sincronizada (LRCLIB), play/pause, volume do Spotify | **sim** |
| **Monitor do PC** | CPU, GPU, RAM, temperaturas, FPS do jogo aberto | **sim** |
| **Ligar o PC** | manda o "pacote mágico" do Wake-on-LAN | não (só o MAC do PC) |
| **Atalhos** | mutar microfone, trocar saída de som, print, mostrar área de trabalho, bloquear, abrir Steam / PowerShell | **sim** |
| **Discord** | quem está na call (com foto), quem está falando, mutar e ensurdecer | **sim** |

Os 8 botões físicos da placa (K1–K8) também funcionam: setas, OK, voltar e início.

---

## O que você precisa

**Obrigatório**

- **FriendlyARM Mini6410** com o Linux de fábrica na NAND (o que vem nela) e a **tela de 4,3" (480x272)** com toque.
- **Cartão SD de 2 GB ou mais.** Cartão bom faz diferença: o sistema roda inteiro nele.
- Um jeito de entrar no Linux de fábrica **uma vez**: **cabo de rede** (telnet) ou **cabo serial** (115200 8N1).
- Um PC para gravar o cartão (Windows, Linux ou Mac).

**Opcional**

- **Adaptador Wi-Fi USB Realtek RTL8191SU** (`0bda:8172`); o driver já vem na imagem. Sem ele, use o cabo de rede.
- **PC com Windows 10/11 + Python 3.11+**, para a ponte (Spotify, Monitor, Atalhos, Discord).
- **MSI Afterburner + RivaTuner** no PC, para temperatura da CPU e FPS dos jogos.

---

## Instalação rápida (imagem pronta)

### 1. Baixe a imagem

Vá em **[Releases](../../releases/latest)** e baixe o `sangallios-sd.img.gz` (não precisa descompactar).

### 2. Grave no cartão SD

Use o **[balenaEtcher](https://etcher.balena.io/)** ou o **[Raspberry Pi Imager](https://www.raspberrypi.com/software/)**
("Use custom" → escolha o `.img.gz` → escolha o cartão → gravar).

O cartão fica com duas partições:

| Partição | Tipo | Conteúdo |
|---|---|---|
| 1 | FAT, 64 MB | `instalar-nand.sh`, `linuxrc`, `LEIA-ME.txt` e um kernel para boot direto pelo SD |
| 2 | ext3, ~1,4 GB | o Debian com o SangalliOS |

> O Windows pode dizer que o cartão "precisa ser formatado" (ele não lê ext3). **Clique em Cancelar.**

### 3. Ensine a placa a ligar pelo cartão (só uma vez)

A Mini6410 sempre liga o kernel da NAND. Trocamos **um arquivo** do sistema de fábrica, o `/linuxrc`, por um
script que procura o cartão do SangalliOS e, se achar, passa a usar o Debian dele. **Sem o cartão, a placa liga o
sistema de fábrica normalmente**, e dá para desfazer quando quiser.

1. Coloque o cartão na placa e ligue-a **na NAND** (chave de boot S2 em **NAND**), com o sistema de fábrica.
2. Entre no Linux de fábrica, de um destes jeitos:
   - **Cabo de rede:** ligue a placa direto no PC (ou no roteador) e configure o PC com um IP da mesma rede,
     por exemplo `192.168.1.10`. O IP de fábrica da placa é **`192.168.1.230`**.
     No Windows, ative o cliente telnet uma vez (`dism /online /Enable-Feature /FeatureName:TelnetClient`) e rode:
     ```
     telnet 192.168.1.230
     ```
     Usuário `root`, sem senha.
   - **Cabo serial:** PuTTY na porta COM, 115200, 8N1. Aperte Enter para aparecer o prompt.
3. Rode:
   ```sh
   sh /sdcard/instalar-nand.sh
   ```
   Deve aparecer `Pronto! Reinicie a placa...`.
4. Reinicie a placa (desligue e ligue).

> Para desfazer: entre no sistema de fábrica (tire o cartão e ligue), coloque o cartão depois de ligada e rode
> `sh /sdcard/instalar-nand.sh desfazer`.

<details>
<summary><b>Alternativa: boot direto pelo cartão (Superboot), sem mexer na NAND</b> (não testada)</summary>

A partição 1 também tem `images/FriendlyARM.ini` (com `Action=Run`) e `images/Linux/zImage`, que é o formato do
**Superboot** da FriendlyARM. Se você gravar o Superboot no cartão com o `SD-Flasher.exe` da FriendlyARM
(opção "ReLayout" e depois o `Superboot6410.bin`) **depois** de gravar a imagem e puser a chave S2 em **SD**, a
placa liga o kernel do cartão com `init=/sbin/init-sd`, sem precisar do passo 3. Esse caminho não foi testado
nesta placa; o caminho testado é o do `linuxrc`.
</details>

### 4. Primeiro boot

- O primeiro boot demora mais (**1 a 2 minutos a mais**): a placa gera as chaves SSH dela.
- Depois aparece a abertura do SangalliOS com a melodia no buzzer, e a tela inicial.
- Se o toque estiver desalinhado, veja [Problemas comuns](#problemas-comuns).

### 5. Internet

- **Cabo de rede:** é só ligar no roteador (DHCP).
- **Wi-Fi:** na tela, **Sistema → Internet → Wi-Fi**, escolha a rede e digite a senha no teclado da tela.

O IP da placa aparece em **Sistema** (primeira linha, "Rede").

### 6. Configure o seu lugar e o seu PC

Entre por SSH (usuário `root`, **sem senha**: troque já, veja abaixo) e edite a configuração:

```sh
ssh root@IP_DA_PLACA
nano /etc/sangallios.conf
```

Veja [Configuração](#configuração) para o que cada linha faz. Depois reinicie: `reboot`.

### 7. Coloque uma senha (recomendado)

A imagem vem com o `root` **sem senha**, para ser fácil de entrar a primeira vez. Na sua rede de casa tudo bem,
mas é melhor pôr uma:

```sh
passwd
```

---

## Ponte do PC (Spotify, Monitor, Atalhos, Discord)

A ponte é um programinha em Python que roda escondido no Windows e responde na porta **8765**, só para a placa.

1. Instale o **Python 3.11+** ([python.org](https://www.python.org/downloads/) ou `winget install Python.Python.3.11`),
   marcando **"Add python.exe to PATH"**.
2. Baixe este repositório (**Code → Download ZIP**) e extraia, por exemplo em `C:\SangalliOS`.
3. Abra o PowerShell na pasta `pc` e rode:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\instalar-ponte.ps1
   ```
   O instalador:
   - instala as bibliotecas (`pycaw`, `winsdk`, `psutil`, `pillow`, `nvidia-ml-py`);
   - cria o `config.json` com o IP da placa;
   - libera a porta 8765 no Firewall (só rede **privada**; ele pede administrador);
   - põe a ponte para abrir junto com o Windows;
   - abre a ponte e mostra o **IP do seu PC**.
4. Coloque esse IP na placa, em `/etc/sangallios.conf` (`PC_IP=...`), e reinicie a placa.

O que cada parte usa:

| Parte | Como funciona | Precisa de |
|---|---|---|
| **Spotify** | lê os controles de mídia do Windows (não precisa de Premium nem de conta de desenvolvedor) | app do Spotify no PC |
| **Letra** | busca na [LRCLIB](https://lrclib.net) e guarda em cache | internet |
| **Monitor do PC** | `psutil` + NVML (placas NVIDIA) + memória compartilhada do Afterburner/RivaTuner | Afterburner para temperatura da CPU; RivaTuner para FPS |
| **Atalhos** | áudio do Windows (`pycaw`) e teclas simuladas | nada |
| **Discord** | RPC local do Discord (`discord-ipc-0`) | um app seu no Discord Developer Portal (abaixo) |

<details>
<summary><b>Configurar o Discord (nomes e fotos de quem está na call)</b></summary>

Sem isto o app do Discord funciona só com o microfone do Windows e o volume do Discord. Com isto ele mostra
quem está na call, quem está falando, e usa o mudo/ensurdecer do próprio Discord.

1. Entre em <https://discord.com/developers/applications> → **New Application** (qualquer nome).
2. Em **OAuth2**: copie o **Client ID** e o **Client Secret**, e adicione o redirect `http://localhost`.
3. Na pasta `pc`, copie `discord_rpc.exemplo.json` para `discord_rpc.json` e cole os dois valores.
4. Reinicie a ponte. Na primeira vez o Discord abre uma janela pedindo autorização: aceite.

O `discord_rpc.json` e o token (`discord_token.json`) ficam só no seu PC e estão no `.gitignore`.
</details>

<details>
<summary><b>Trocar a saída de som (headset ↔ monitor)</b></summary>

No `config.json` da pasta `pc`, `troca_entre` diz entre quais saídas o botão alterna (um pedaço do nome de cada
uma, como aparece no Windows) e `apelidos` dá nomes curtos para a tela:

```json
{
  "placa_ip": "192.168.0.215",
  "porta": 8765,
  "troca_entre": ["G733", "PHL"],
  "apelidos": [["G733", "Headset G733"], ["PHL", "Monitor"]]
}
```

Com `troca_entre` vazio, o botão passa por todas as saídas.
</details>

---

## Configuração

### Na placa: `/etc/sangallios.conf`

```ini
PC_IP=192.168.0.100        # IP do PC com a ponte (ipconfig no Windows)
PC_PORTA=8765
PC_MAC=                    # MAC do PC, para "Ligar o PC" (getmac /v no Windows)
LOCAL_NOME=Porto Alegre    # nome que aparece no relógio de mesa
LATITUDE=-30.03            # lugar do clima
LONGITUDE=-51.23
```

Para pegar latitude e longitude: no Google Maps, clique com o botão direito no lugar e clique nos números.

Outros arquivos:

| Arquivo | Para quê |
|---|---|
| `/etc/lsa-tema` | tema de cor (`verde`, `azul`, `roxo`, `laranja`); dá para trocar na tela, em Sistema |
| `/etc/toque.conf` | calibração do toque (`toque calibrar` refaz) |
| `/etc/wpa_supplicant/wpa_supplicant.conf` | redes Wi-Fi salvas (a tela preenche) |
| `/etc/network/interfaces` | cabo (eth0) e Wi-Fi (wlan0) por DHCP |

### Wake-on-LAN ("Ligar o PC")

Além do `PC_MAC`, o PC precisa aceitar: na **BIOS**, ligue "Wake on LAN" / "Power On by PCI-E" e desligue o
"ErP"; no Windows, em **Gerenciador de Dispositivos → placa de rede → Gerenciamento de energia**, marque
"Permitir que este dispositivo ligue o computador". Funciona pelo cabo de rede do PC.

---

## Como funciona

```mermaid
flowchart LR
  subgraph NAND["NAND (sistema de fábrica)"]
    K["kernel 2.6.38"] --> L["/linuxrc do SangalliOS"]
  end
  L -- "achou o cartão" --> I["/sbin/init-sd (no SD)"]
  L -- "sem cartão" --> F["Linux de fábrica"]
  I --> D["Debian 8 (init)"]
  D --> R["/etc/rc.local"]
  R --> S["serviços lsa-*<br/>clima, futebol, F1, cotação,<br/>notícias, spotify"]
  R --> T["toque<br/>(touch → mouse PS/2)"]
  D --> G["getty (autologin tty1)"] --> A["lsa → lsa.py<br/>(pygame no framebuffer)"]
  S -- "/var/cache/lsa/*.json" --> A
  subgraph PC["PC com Windows"]
    P["spotify_ponte.pyw<br/>porta 8765"]
  end
  S -- "HTTP" --> P
  A -- "HTTP (comandos)" --> P
```

- **Boot:** o kernel da NAND chama o `/linuxrc`. O do SangalliOS ([`nand/linuxrc`](nand/linuxrc)) espera o cartão
  aparecer, monta a partição 2, faz `pivot_root` para ela e chama o [`/sbin/init-sd`](placa/sbin/init-sd), que
  monta `/proc`, `/sys` e `/dev` e passa para o `init` do Debian.
- **Tela:** o `getty` faz login automático na `tty1`; o `.profile` chama o [`lsa`](placa/usr/local/bin/lsa), que
  abre o [`lsa.py`](placa/usr/local/bin/lsa.py) (pygame direto no framebuffer, 16 bits). Quando o app sai
  (desligar, reiniciar, terminal), o `lsa` faz a ação e abre a tela de novo.
- **Toque:** o touchscreen da Mini6410 é "1-wire" e o SDL não entende. O serviço [`toque`](placa/usr/local/sbin/toque)
  (Perl) lê `/dev/touchscreen-1wire` e escreve pacotes de mouse PS/2 num FIFO (`/dev/toque-mouse`) que o SDL lê.
- **Dados:** cada serviço `lsa-*` busca uma coisa na internet e grava um JSON em `/var/cache/lsa`. A tela só lê
  esses arquivos, então nunca trava por causa da rede. O [`netwatch`](placa/usr/local/sbin/netwatch) refaz a
  conexão se cair e avisa os serviços (`SIGUSR1`) quando a internet volta.
- **Desempenho:** é um ARM11 de 533 MHz rodando Python. Cada tela é montada uma vez e guardada; por quadro só se
  redesenham as partes animadas. A tela inicial parada usa ~9% de CPU.

---

## Estrutura do repositório

```
SangalliOS/
├── placa/                      arquivos que vão na placa (mesmos caminhos do sistema)
│   ├── etc/
│   │   ├── sangallios.conf     configuração (IP do PC, MAC, lugar do clima)
│   │   ├── rc.local            sobe os serviços no boot
│   │   └── network/interfaces  cabo e Wi-Fi
│   ├── sbin/init-sd            início do boot pelo cartão
│   ├── root/reinicia_tela.sh   reinicia a interface
│   └── usr/local/
│       ├── bin/lsa.py          a interface (pygame)
│       ├── bin/lsa             laço que abre a interface e faz as ações
│       ├── bin/placa.py        LEDs e buzzer
│       ├── bin/lsa_wifi.py     tela do Wi-Fi
│       ├── sbin/lsa-*          serviços de dados (clima, futebol, f1, spotify...)
│       ├── sbin/toque          touchscreen → mouse
│       ├── sbin/netwatch       vigia da rede
│       └── share/lsa/          fontes, ícones, logos
├── nand/
│   ├── linuxrc                 o /linuxrc que vai na NAND
│   └── instalar-nand.sh        instala (ou desfaz) o linuxrc
├── pc/                         ponte do Windows
│   ├── spotify_ponte.pyw       servidor HTTP (porta 8765)
│   ├── monitor_pc.py           CPU, GPU, RAM, FPS
│   ├── atalhos_pc.py           atalhos e áudio do Windows
│   ├── discord_rpc.py          RPC do Discord
│   ├── instalar-ponte.ps1      instalador
│   └── icones/                 gera o pacote de ícones da tela
├── ferramentas/
│   ├── gera_imagem.sh          gera a imagem do cartão a partir de uma placa
│   ├── envia_imagem.py         manda a imagem crua da placa para o PC (rede local)
│   ├── recebe_imagem.py        recebe no PC e já comprime
│   ├── captura_tela.py         print da tela da placa pelo SSH
│   └── toca.pl                 simula toques (testes por SSH)
└── docs/imagens/               capturas de tela
```

### Atualizar só o código (sem regravar o cartão)

```sh
# do PC, na pasta do repositório
scp placa/usr/local/bin/lsa.py root@IP_DA_PLACA:/usr/local/bin/
ssh root@IP_DA_PLACA sh /root/reinicia_tela.sh
```

---

## Problemas comuns

<details>
<summary><b>A placa liga o sistema de fábrica (Qtopia) em vez do SangalliOS</b></summary>

- O cartão está bem colocado? A placa espera ~3 s pelo cartão.
- Rodou o `instalar-nand.sh`? No Linux de fábrica, `head -3 /linuxrc` tem que mostrar `# /linuxrc da NAND`.
- Gravou a imagem inteira (as duas partições)? No Linux, `fdisk -l` deve mostrar a partição 2 como Linux.
- Se existir o arquivo `/sangallios-desligado` na NAND, o SangalliOS é pulado de propósito.
</details>

<details>
<summary><b>O toque está desalinhado</b></summary>

A imagem vem com a calibração da minha tela. Se na sua o toque cair fora do lugar, recalibre por SSH:

```sh
kill $(pgrep -f "lsa.py /tmp/lsa-acao")          # fecha a interface (ou: na tela, Sistema → Terminal)
mv /usr/local/sbin/toque /root/toque              # tira o serviço do toque do ar por um momento
pkill -x toque
perl /root/toque calibrar                         # toque nos 3 alvos que aparecem na tela
mv /root/toque /usr/local/sbin/toque              # o serviço volta sozinho em 2 s
sh /root/reinicia_tela.sh
```
</details>

<details>
<summary><b>Spotify / Monitor / Atalhos dizem que o PC está desligado</b></summary>

- A ponte está aberta? No PC: `Invoke-WebRequest http://127.0.0.1:8765/estado`.
- O `PC_IP` em `/etc/sangallios.conf` está certo? Na placa: `wget -qO- http://IP_DO_PC:8765/estado`.
- `403 proibido`: o `placa_ip` no `config.json` do PC não bate com o IP da placa (deixe vazio para aceitar a rede toda).
- O Firewall: a rede do Windows tem que estar como **Privada**.
- Log da ponte: `pc/spotify_ponte.log`. Log da placa: `/var/log/lsa-spotify.log`.
</details>

<details>
<summary><b>A tela ficou preta ou travou</b></summary>

```sh
ssh root@IP_DA_PLACA
sh /root/reinicia_tela.sh
tail -30 /var/log/lsa.log
```
</details>

<details>
<summary><b>O cartão ficou "somente leitura"</b></summary>

Cartão SD velho pode dar erro de gravação; o Linux então trava o cartão em somente leitura para não estragar mais.
Reinicie; se repetir, troque o cartão (regrave a imagem num novo).
</details>

---

## Créditos e licenças

- Interface feita a partir da tela da Mini6410 do **LSA (PUCRS)**.
- Fonte **[Inter](https://rsms.me/inter/)** (SIL Open Font License, em `placa/usr/local/share/lsa/fontes/LICENSE.txt`).
- Ícones **[Material Icons](https://fonts.google.com/icons)** (Apache 2.0) e **[Simple Icons](https://simpleicons.org/)** (CC0).
  Logos de Spotify, Discord, Steam etc. são marcas dos seus donos.
- Dados: [Open-Meteo](https://open-meteo.com/), ESPN, [AwesomeAPI](https://docs.awesomeapi.com.br/),
  g1/ge (RSS), [LRCLIB](https://lrclib.net/).
- Sistema: Debian 8 "jessie" (armel) e o kernel 2.6.38 da FriendlyARM.

O código do SangalliOS está sob a licença MIT (veja [LICENSE](LICENSE)).
