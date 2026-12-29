# Debian Ug

![Banner Debian Ug](assets/banner.png)

**Debian Ug** è un task manager e monitor di sistema leggero per **Debian 13** con **Xfce**. Mostra CPU, RAM, GPU, VRAM, GTT, dischi e processi in un'unica finestra, in italiano.

È pensato per restare aperto mentre si lavora: un solo file Python, interfaccia GTK 3, lettura diretta di `/proc` e `/sys`. Non usa `psutil` e non apre dispositivi DRM propri.

L'icona è originale: un monitor di sistema unito a una spirale disegnata per questo progetto. Non è il logo ufficiale Debian né l'icona di Gestione attività di Windows.

## Anteprima

Scheda **Processi**:

![Debian Ug, scheda Processi](media/screenshot-processi.png)

Scheda **Dischi**:

![Debian Ug, scheda Dischi](media/screenshot-dischi.png)

Aggiornamento live dei valori e dei grafici, poi passaggio alla scheda Dischi:

![Animazione Debian Ug](media/debian-ug.gif)

Icona nella finestra, nel pannello Xfce e sul desktop:

![Icona nella barra del titolo](media/screenshot-icona-finestra.png)

![Voce Debian Ug nel pannello](media/screenshot-pannello.png)

![Launcher sul desktop](media/screenshot-icona-desktop.png)

Icona grande:

![Icona Debian Ug](assets/debian-ug-512.png)

## Cosa va bene

- **Cinque riquadri sempre visibili**: CPU (percentuale, frequenza, load, temperatura, barre per core), RAM, GPU, GTT e DISCO. Ogni riquadro di memoria mostra **usata / totale / libera**.
- **Grafici degli ultimi due minuti** per CPU, RAM, VRAM, GTT e occupazione disco, con assi `-2 min` / `ora`.
- **Tabella processi** con PID, nome, utente, CPU %, RAM, GPU %, VRAM e GTT. Si può filtrare, ordinare, vedere i dettagli e terminare un processo con conferma.
- **Scheda Dischi** separata: capacità di `/` e `/boot/efi`, grafico lettura/scrittura e spazio libero nel tempo.
- **Istanza unica**: un secondo avvio riporta in primo piano la finestra già aperta. `--dischi` apre direttamente la scheda Dischi.
- **Intervallo regolabile** (1 s, 2 s, 5 s) e pausa. Il valore predefinito è 2 secondi, così il programma resta leggero.
- **Adatto a una macchina con GPU AMD a memoria unificata**: distingue VRAM e GTT, cosa che un task manager generico spesso non fa.

Sulla macchina di prova (mini PC con Ryzen 7 7735HS e Radeon 680M) la finestra a 1760×1200 mostra subito llama-server in cima per VRAM, LM Studio e il compositor, senza dover aprire altri strumenti.

## Peso sull'hardware

Misure prese sul processo `python3 k16-taskmanager.py` a finestra aperta, scheda Processi, intervallo 2 s. Campione CPU: 8,01 secondi a riposo. Orario di Roma: 29 dicembre 2026, 20:25 CET.

| Voce | Valore misurato |
|---|---|
| RSS / RAM del processo | 80 652 KiB (78,8 MiB) |
| Dimensione virtuale | 490 180 KiB |
| Thread | 5 |
| CPU media a riposo (8,01 s) | 2,372 % |
| VRAM del processo | 0 B (nessun file descriptor DRM/render) |
| GTT del processo | 0 B |

Memoria di sistema nello stesso momento, con il modello locale già caricato (il carico VRAM è del modello, non di Debian Ug):

| Pool | Usata | Totale | Libera |
|---|---|---|---|
| VRAM | 15,64 GiB | 16,00 GiB | 364,2 MiB |
| GTT | 266,7 MiB | 7,68 GiB | 7,42 GiB |
| RAM | 4,350 GiB | 15,361 GiB | 11,012 GiB |

Debian Ug resta sotto gli 80 MiB di RSS, usa circa il 2 % di un core a riposo e non occupa VRAM. Il costo principale è il ridisegno GTK ogni 2 secondi, non la GPU.

## Requisiti

- Debian 13 o distribuzione Linux con `/proc` e `/sys`
- Python 3
- GTK 3 e PyGObject (`python3-gi`, `gir1.2-gtk-3.0`)
- Cairo per i grafici (`python3-cairo` / PyGObject Cairo)
- Sessione grafica X11 (provato su Xfce)

Pacchetti tipici su Debian:

```bash
sudo apt install python3 python3-gi gir1.2-gtk-3.0 python3-cairo
```

## Avvio

Dalla cartella del progetto:

```bash
python3 k16-taskmanager.py
python3 k16-taskmanager.py --dischi
python3 k16-taskmanager.py --dump
```

Installazione utente, con icona e launcher:

```bash
mkdir -p "$HOME/bin" "$HOME/.local/share/applications" "$HOME/.local/share/icons/hicolor/256x256/apps"
cp k16-taskmanager.py debian-ug.png "$HOME/bin/"
cp debian-ug.desktop "$HOME/.local/share/applications/debian-ug.desktop"
cp assets/debian-ug-256.png "$HOME/.local/share/icons/hicolor/256x256/apps/debian-ug.png"
# opzionale: copia anche 16, 24, 32, 48, 64, 128 e 512 nelle rispettive cartelle hicolor
```

Poi avvia **Debian Ug** dal menu Applicazioni → Sistema, oppure:

```bash
python3 "$HOME/bin/k16-taskmanager.py"
```

`--dump` stampa un riepilogo testuale senza aprire la finestra.

## File

| File | Contenuto |
|---|---|
| `k16-taskmanager.py` | Applicazione completa |
| `debian-ug.png` | Icona 256×256 usata dalla finestra |
| `debian-ug.desktop` | Voce di menu / launcher |
| `assets/` | Icone 16–512 px e banner |
| `media/` | Screenshot e GIF |

## Note

- L'interfaccia è in italiano.
- I valori GPU/VRAM/GTT dipendono dai nodi esposti dal driver (`amdgpu` sulla macchina di prova). Se un nodo manca, il riquadro mostra `n/d`.
- Il nome **Debian Ug** è quello dell'applicazione. La spirale nell'icona è un disegno originale, non il marchio Debian.
