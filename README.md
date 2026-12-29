# Debian Ug

![Banner Debian Ug](assets/banner.png)

**Debian Ug 1.2.0** è un task manager e monitor di sistema leggero per **Debian 13**. Mostra CPU, RAM, GPU, VRAM, GTT, dischi, processi e la scheda Info in un'unica finestra, in italiano.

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
- **Tema blu notte**, vicino ai colori dell'icona.

## Peso del processo

Misure prese solo sul processo `python3 k16-taskmanager.py`, finestra aperta, scheda Processi, intervallo 2 s. Campione CPU: 8,000 secondi a riposo. Orario di Roma: 29 dicembre 2026, 20:07 CET.

| Voce | Valore misurato |
|---|---|
| RSS / RAM del processo | 80 708 KiB (78,8 MiB) |
| Thread | 5 |
| CPU media a riposo (8,000 s) | 3,500 % |
| VRAM propria | 0 B |
| GTT propria | 0 B |

Debian Ug resta sotto gli 80 MiB di RSS, usa pochi punti percentuali di un core a riposo e non occupa VRAM né GTT.

## Requisiti

| Voce | Valore |
|---|---|
| Sistema | Debian 13 (trixie). Riferimento di prova: Debian 13.8 |
| Python | 3.9 o superiore. Riferimento di prova: Python 3.13.5 |
| Pacchetti | `python3`, `python3-gi`, `gir1.2-gtk-3.0`, `python3-cairo` |
| Librerie | GTK 3.24, PyGObject, Cairo |
| RAM | almeno 128 MiB liberi per l'applicazione |
| Disco | almeno 2 MiB per programma, icona e launcher |
| Grafica | sessione X11. Riferimento di prova: Xfce su X11 |
| Kernel | `/proc` e `/sys` montati |

I valori GPU, VRAM e GTT compaiono quando il driver espone i nodi corrispondenti. Se un nodo manca, il riquadro mostra `n/d`. La frequenza RAM compare solo se il sistema la rende leggibile; altrimenti il riquadro mostra `n/d`.

## Installazione su Debian / Linux

Dalla cartella del progetto:

```bash
chmod +x install.sh uninstall.sh build-deb.sh
./install.sh
```

Senza privilegi di root, `install.sh` installa per l'utente corrente:

- `~/bin/debian-ug`
- `~/bin/k16-taskmanager.py`
- `~/bin/VERSION`
- copia in `~/.local/lib/debian-ug/` usata anche dall'aggiornamento GitHub
- icona in `~/.local/share/icons/hicolor/`
- launcher `~/.local/share/applications/debian-ug.desktop`

Se i pacchetti GTK mancano, installali prima:

```bash
sudo apt update
sudo apt install python3 python3-gi gir1.2-gtk-3.0 python3-cairo
```

Come root, `install.sh` copia i file in `/usr/local`.

Avvio dopo l'installazione utente:

```bash
~/bin/debian-ug
~/bin/debian-ug --dischi
~/bin/debian-ug --info
~/bin/debian-ug --check-update
```

Oppure dal menu **Applicazioni → Sistema → Debian Ug**.

### Pacchetto `.deb`

Costruzione:

```bash
./build-deb.sh
```

Installazione:

```bash
sudo apt install ./dist/debian-ug_1.2.0_all.deb
```

Il pacchetto e' anche allegato alla release GitHub:
`https://github.com/LOGANFOREWORD/debian-ug/releases`

Avvio:

```bash
debian-ug
debian-ug --dischi
debian-ug --info
```

## Disinstallazione

Installazione utente:

```bash
./uninstall.sh
```

Per togliere anche la copia in `~/bin`:

```bash
./uninstall.sh --purge-live
```

Pacchetto `.deb`:

```bash
sudo apt remove debian-ug
```

Installazione di sistema fatta da root con `install.sh`:

```bash
sudo ./uninstall.sh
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
| `debian-ug.png` | Icona usata dalla finestra |
| `debian-ug.desktop` | Voce di menu / launcher |
| `install.sh` | Installer Debian/Linux |
| `uninstall.sh` | Disinstallazione |
| `build-deb.sh` | Costruisce il pacchetto `.deb` |
| `dist/debian-ug_1.2.0_all.deb` | Pacchetto Debian 1.2.0 |
| `assets/` | Icone 16–512 px e banner |
| `media/` | Screenshot e GIF della sola finestra |

## Note

- L'interfaccia è in italiano.
- Serve una sessione grafica X11.
- Gli aggiornamenti si controllano e si installano dalla scheda **Info**, collegata a `https://github.com/LOGANFOREWORD/debian-ug`.
- Il nome **Debian Ug** è quello dell'applicazione. La spirale nell'icona è un disegno originale, non il marchio Debian.
