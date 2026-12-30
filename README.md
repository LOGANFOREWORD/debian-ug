# Debian Ug

![Banner Debian Ug](assets/banner.png)

**Debian Ug 1.3.1** è un task manager e monitor di sistema leggero per **Debian 13**. Mostra CPU, RAM, GPU, VRAM, GTT, dischi, processi e la scheda Info in un'unica finestra, in italiano.

È un solo file Python con interfaccia GTK 3. Legge `/proc` e `/sys` direttamente. Non usa `psutil` e non apre dispositivi DRM propri.

L'icona è originale: un monitor di sistema unito a una spirale disegnata per questo progetto. Non è il logo ufficiale Debian né l'icona di Gestione attività di Windows.

## Anteprima

Scheda **Processi**:

![Debian Ug, scheda Processi](media/screenshot-processi.png)

Scheda **Dischi**:

![Debian Ug, scheda Dischi](media/screenshot-dischi.png)

Scheda **Info**:

![Debian Ug, scheda Info](media/screenshot-info.png)

Aggiornamento live della finestra, poi passaggio Processi, Dischi e Info:

![Animazione Debian Ug](media/debian-ug.gif)

Icona grande:

![Icona Debian Ug](assets/debian-ug-512.png)

## Cosa fa

- **Cinque riquadri sempre visibili**: CPU (percentuale, frequenza, load, temperatura e quadratini dei core a destra), RAM con frequenza, GPU, GTT e DISCO. Ogni riquadro di memoria mostra **usata / totale / libera**.
- **Grafici degli ultimi due minuti** per CPU, RAM, VRAM, GTT e occupazione disco, con assi `-2 min` / `ora`.
- **Tabella processi** con PID, nome, utente, CPU %, RAM, GPU %, VRAM e GTT. Si può filtrare, ordinare, vedere i dettagli e terminare un processo con conferma.
- **Scheda Dischi** separata: capacità di `/` e `/boot/efi`, grafico lettura/scrittura e spazio libero nel tempo.
- **Scheda Info**: versione installata, controllo aggiornamenti sul repository GitHub `LOGANFOREWORD/debian-ug` e installazione della versione nuova. L'aggiornamento non usa token, fa un backup, sostituisce i file dell'app e riavvia Debian Ug. Non cancella modelli.
- **Un solo logo** nella finestra, nella barra del titolo.
- **Istanza unica**: un secondo avvio riporta in primo piano la finestra già aperta. `--dischi` apre la scheda Dischi, `--info` apre la scheda Info.
- **Aggiornamento automatico** ogni 2 secondi, senza controlli di pausa o intervallo in barra.
- **Tema blu notte**, vicino ai colori dell'icona. L'intestazione della tabella processi non ha una fascia contrastata. La scheda CPU ha lo stesso sfondo delle altre schede e mostra un quadratino per ogni core.

## Peso del processo

Misure sul processo `python3 k16-taskmanager.py`, finestra aperta, scheda Processi, intervallo 2 s. Campione CPU: 8,000 secondi a riposo. Ambiente di misura: sessione Xvfb, stesso metodo prima e dopo la 1.3.0.

| Voce | 1.2.0 | 1.3.0 |
|---|---|---|
| RSS / RAM del processo | 70 404 KiB (68,8 MiB) | 71 316 KiB (69,6 MiB) |
| Thread | 6 | 5 |
| CPU media a riposo (8,000 s) | 1,375 % | 0,375 % |

La 1.3.0 usa circa un quarto della CPU a riposo della 1.2.0. L'RSS resta sotto i 70 MiB.

## Requisiti

| Voce | Valore |
|---|---|
| Sistema | Debian 13 (trixie). Riferimento di prova: Debian 13.8 |
| Python | 3.9 o superiore. Riferimento di prova: Python 3.13.5 |
| Pacchetti | `python3`, `python3-gi`, `python3-gi-cairo`, `gir1.2-gtk-3.0`, `python3-cairo` |
| Librerie | GTK 3.24, PyGObject, Cairo |
| RAM | almeno 128 MiB liberi per l'applicazione |
| Disco | almeno 2 MiB per programma, icona e launcher |
| Grafica | sessione X11. Riferimento di prova: Xfce su X11 |
| Kernel | `/proc` e `/sys` montati |

I valori GPU, VRAM e GTT compaiono quando il driver espone i nodi corrispondenti. Se un nodo manca, il riquadro mostra `n/d`. La frequenza RAM compare solo se il sistema la rende leggibile; altrimenti il riquadro mostra `n/d`.

## Installazione sul K16

Un comando, senza clonare il repository:

```bash
curl -fsSL https://github.com/LOGANFOREWORD/debian-ug/releases/latest/download/install.sh | bash
```

Poi avvia `~/.local/bin/debian-ug` oppure **Applicazioni → Sistema → Debian Ug**.

Lo stesso installer, dalla cartella del progetto:

```bash
chmod +x install.sh uninstall.sh build-deb.sh pack-release.sh
./install.sh
```

Senza privilegi di root, `install.sh` installa o aggiorna l'utente corrente:

- `~/.local/bin/debian-ug`
- `~/.local/lib/debian-ug/` (programma, versione, icona)
- copia di compatibilità in `~/bin/` usata anche dall'aggiornamento GitHub
- icone in `~/.local/share/icons/hicolor/`
- launcher `~/.local/share/applications/debian-ug.desktop`

Rilanciare `./install.sh` aggiorna i file sopra l'installazione già presente.

Se i pacchetti GTK mancano, installali prima:

```bash
sudo apt update
sudo apt install python3 python3-gi python3-gi-cairo gir1.2-gtk-3.0 python3-cairo
```

L'installer utente non chiede sudo e non usa `sudo -n`.

Installazione di sistema, da root:

```bash
sudo ./install.sh --system
```

Oppure con il pacchetto `.deb` della release:

```bash
sudo apt install ./debian-ug_1.3.1_all.deb
```

Avvio:

```bash
debian-ug
debian-ug --dischi
debian-ug --info
debian-ug --check-update
```

Oppure dal menu **Applicazioni → Sistema → Debian Ug**.

### Pacchetto `.deb`

Costruzione:

```bash
./build-deb.sh
./pack-release.sh
```

Il pacchetto e gli altri file della release sono su:
`https://github.com/LOGANFOREWORD/debian-ug/releases`

## Disinstallazione

Installazione utente:

```bash
./uninstall.sh
```

Per togliere anche la copia legacy in `~/bin`:

```bash
./uninstall.sh --purge-live
```

Oppure:

```bash
./install.sh --uninstall --purge-live
```

Pacchetto `.deb`:

```bash
sudo apt remove debian-ug
```

Installazione di sistema:

```bash
sudo ./install.sh --system --uninstall
```

## Avvio dal codice sorgente

```bash
python3 k16-taskmanager.py
python3 k16-taskmanager.py --dischi
python3 k16-taskmanager.py --info
python3 k16-taskmanager.py --dump
python3 k16-taskmanager.py --check-update
```

`--dump` stampa un riepilogo testuale senza aprire la finestra.
`--check-update` legge la versione pubblicata su GitHub, senza token.

## File

| File | Contenuto |
|---|---|
| `k16-taskmanager.py` | Applicazione completa |
| `VERSION` | Versione pubblicata, letta dalla scheda Info |
| `CHANGELOG.md` | Novità delle versioni |
| `debian-ug.png` | Icona usata dalla finestra |
| `debian-ug.desktop` | Voce di menu / launcher |
| `install.sh` | Installer Debian/Linux, anche in un comando |
| `uninstall.sh` | Disinstallazione |
| `build-deb.sh` | Costruisce il pacchetto `.deb` |
| `pack-release.sh` | Costruisce `.deb`, tarball e SHA256SUMS |
| `assets/` | Icone 16–512 px e banner |
| `media/` | Screenshot e GIF della sola finestra |

## Note

- L'interfaccia è in italiano.
- Serve una sessione grafica X11.
- Gli aggiornamenti si controllano e si installano dalla scheda **Info**, collegata a `https://github.com/LOGANFOREWORD/debian-ug`.
- Il nome **Debian Ug** è quello dell'applicazione. La spirale nell'icona è un disegno originale, non il marchio Debian.
