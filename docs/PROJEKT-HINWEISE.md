# Projekt: P-touch Etiketten-Add-on für Home Assistant

## Ziel
Mein Brother P-touch PT-P700 (nur USB) hängt am Raspberry Pi mit Home Assistant OS.
Ein eigenes HA-Add-on stellt eine Web-UI (Ingress, Seitenleiste) und eine HTTP-API bereit,
damit ich Etiketten aus dem Browser und aus Skripten/Automationen drucken kann.

## Setup
- Hardware: Raspberry Pi (aarch64) mit HA OS, Drucker per USB
- Drucker-Tool: ptouch-print (Dominic Radermacher), wird im Dockerfile aus dem Git-Repo gebaut (Tag per ARG PTOUCH_REF)
- Web: Python Flask + waitress auf Port 8099, Ingress aktiv, kein Port nach außen
- Repo: GitHub `ptouch-ha`, aufgebaut als Add-on-Repository (repository.yaml + Ordner ptouch_label/)
- HA-Config liegt per Samba als Laufwerk Z: am PC; rest_command in eigener rest_command.yaml, Skripte in scripts.yaml

## Regeln für die Zusammenarbeit
- Immer vollständige, direkt einfügbare Dateien liefern, jeweils mit Pfad im Repo
- Bei jeder Änderung am Add-on: Version in config.yaml erhöhen und CHANGELOG.md ergänzen
- HA-YAML getrennt nach Zieldatei liefern
- Auf meine HA-Instanz nur lesend zugreifen; Schreibaktionen nur, wenn ich sie ausdrücklich freigebe
- Sprich mich mit "du" an

## Bekannte Eigenheiten
- PT-P700 muss aus dem Editor-Lite-Modus sein (Taste halten, bis die grüne LED erlischt)
- ptouch-print ab v1.7: mehrzeilig mit `--text "Zeile 1" --newline "Zeile 2"`
- Supervisor ab 2026.04: kein BUILD_FROM mehr, Basis-Image direkt per FROM im Dockerfile
- Add-on-Hostname für rest_command: lokal `local-ptouch-label`, aus dem GitHub-Repo laut Info-Seite

## Stand
- v0.1.0: Grundgerüst, noch nicht auf echter Hardware gebaut/getestet
- Ideen: Vorlagen (Datum, QR-Code, Sicherungsbeschriftung), Bandinfo als Sensor,
  mehrere Etiketten in einem Durchgang, Bild-/PNG-Upload
