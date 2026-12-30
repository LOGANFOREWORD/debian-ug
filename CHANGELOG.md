# Changelog

## 1.3.0 - 30 dicembre 2026

- Tolta la fascia contrastata dell'intestazione tabella processi (PID, Nome, Utente, CPU %, RAM, GPU %, VRAM, GTT). L'intestazione usa lo stesso sfondo delle righe, testo e freccia di ordinamento restano leggibili.
- Tolto il riquadro contrastato intorno ai quadratini dei core nella scheda CPU. I quadratini restano.
- I colori delle righe processo restano quelli della 1.2.0.
- Raccolta piu' leggera: meno file `/proc` per processo, cache di hwmon, frequenze CPU, dischi e client DRM, icone caricate una sola volta, etichette e tabella aggiornate solo se cambiano o se la scheda e' visibile.
- Installer rifatto: installazione utente senza sudo, aggiornamento sopra una installazione esistente, disinstallazione, pacchetto `.deb`, voce di menu e icona. Su Debian 13 serve anche `python3-gi-cairo` per i grafici. Un comando per il K16:
  `curl -fsSL https://github.com/LOGANFOREWORD/debian-ug/releases/latest/download/install.sh | bash`

## 1.2.0 - 29 dicembre 2026

- Un solo logo, quadratini dei core, frequenza RAM, scheda Info con aggiornamenti da GitHub.
