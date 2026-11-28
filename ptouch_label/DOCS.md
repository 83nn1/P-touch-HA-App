# P-touch Etiketten

Druckt Etiketten auf einem per USB angeschlossenen Brother P-touch (getestet werden soll der PT-P700).

## Vor dem ersten Start
1. Drucker per USB am Raspberry Pi anschließen und einschalten, Band einlegen.
2. **Editor-Lite-Modus ausschalten:** Editor-Lite-Taste gedrückt halten, bis die grüne LED erlischt.
   Sonst meldet sich der Drucker als USB-Laufwerk statt als Drucker.
3. Add-on starten und im Log nachsehen, ob `Drucker gefunden.` erscheint.

## Bedienung
- **Seitenleiste → Etiketten:** Text eingeben, Vorschau ansehen, drucken.
- Ohne Größenangabe wählt ptouch-print die Schriftgröße passend zur Bandbreite.

## API (für rest_command)
Aus Home Assistant erreichbar unter `http://<hostname>:8099`.
Den Hostnamen findest du auf der Info-Seite des Add-ons
(lokal installiert: `local-ptouch-label`).

| Methode | Pfad | Zweck |
|---|---|---|
| GET | `/api/status` | Drucker- und Bandinfo |
| GET | `/api/fonts` | Verfügbare Schriften |
| POST | `/api/preview` | PNG-Vorschau |
| POST | `/api/print` | Drucken |

Body (JSON):
```json
{ "text": "Zeile 1\nZeile 2", "fontsize": 32, "font": "DejaVu Sans:bold", "copies": 1 }
```
Nur `text` ist Pflicht.

## Optionen
- `log_level`: `debug` zeigt jeden ptouch-print-Aufruf im Log.
