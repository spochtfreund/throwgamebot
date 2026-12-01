# Technische Spezifikation

## Ziel

Der "Besserer Werfer"-Bot wird als Telegram-Bot umgesetzt und dient zur Verwaltung von Werferserien zwischen jeweils zwei Spielern.

Der Bot übernimmt:

- Anlage von Serien
- Erfassung von Spielen
- Berechnung von Punkteständen
- Überwachung der Endbedingungen
- Historisierung aller Spiele
- Korrektur durch Markierung von Spielen als INVALID

Der Bot ist die einzige Benutzerschnittstelle.

---

# Technologieentscheidung

## Telegram

Die Interaktion erfolgt ausschließlich über einen Telegram-Bot.

Vorteile:

- sofort nutzbar
- keine eigene Oberfläche erforderlich
- mobilfreundlich
- einfache Verteilung an weitere Nutzer

---

## Programmiersprache

```text
Python 3.x
```

---

## Datenspeicherung

### Entscheidung

Es wird keine Datenbank verwendet.

Stattdessen erfolgt die Speicherung dateibasiert über JSON-Dateien.

---

## Begründung

Die Datenmengen sind sehr klein.

Selbst bei vielen Spielern entstehen nur wenige hundert bis wenige tausend Spiele.

Die Vorteile einer Datenbank überwiegen den zusätzlichen Aufwand nicht.

Vorteile der Dateispeicherung:

- einfache Installation
- keine Datenbank erforderlich
- einfache Datensicherung
- transparente Datenhaltung
- einfache Wiederverwendbarkeit für andere Nutzer
- einfache Fehlersuche

---

# Verzeichnisstruktur

```text
werfer_bot/
│
├── bot.py
├── config.ini
│
├── data/
│   ├── series/
│   └── archive/
│
├── models/
│   ├── game.py
│   ├── series.py
│   └── manager.py
│
└── logs/
```

---

# Konfiguration

## config.ini

```ini
[telegram]
bot_token=

[system]
data_dir=data
```

---

# Serienidentifikation

Serien werden nicht über den Seriennamen identifiziert.

Die technische Identifikation erfolgt ausschließlich über die beiden Telegram-User-IDs der Teilnehmer.

Beispiel:

```text
12345678_98765432.json
```

Dabei werden die beiden User-IDs immer aufsteigend sortiert.

Dadurch ergibt sich unabhängig von der Reihenfolge:

```text
12345678_98765432.json
```

und niemals zusätzlich:

```text
98765432_12345678.json
```

---

# Aktive Serien

Aktive Serien befinden sich im Verzeichnis:

```text
data/series/
```

Dateinamen:

```text
12345678_98765432.json
```

Für zwei Teilnehmer darf immer nur genau eine aktive Serie existieren.

Eine zweite aktive Serie derselben Teilnehmer ist nicht zulässig.

---

# Abgeschlossene Serien

Wird eine Serie beendet, wird die Datei verschoben.

Aus:

```text
data/series/12345678_98765432.json
```

wird beispielsweise:

```text
data/archive/12345678_98765432_closed0.json
```

Weitere abgeschlossene Serien derselben Teilnehmer:

```text
12345678_98765432_closed1.json
```

```text
12345678_98765432_closed2.json
```

```text
12345678_98765432_closed3.json
```

usw.

Die Nummer wird automatisch fortlaufend vergeben.

Dadurch bleiben sämtliche historischen Serien dauerhaft erhalten.

---

# Serienlogik

Für dieselben Teilnehmer gilt:

```text
0 oder 1 aktive Serie
beliebig viele abgeschlossene Serien
```

Erst wenn die aktive Serie beendet wurde, kann eine neue Serie zwischen denselben Teilnehmern erstellt werden.

---

# Datenmodell

## Series

Repräsentiert eine komplette Serie.

Attribute:

```text
series_name

player1_id
player2_id

player1_name
player2_name

max_games
end_date

created_at
finished_at

status

games[]
```

---

## Status einer Serie

Mögliche Werte:

```text
ACTIVE
FINISHED
```

---

## Game

Repräsentiert ein einzelnes Spiel.

Attribute:

```text
game_id

timestamp

challenger_id
opponent_id

challenger_name
opponent_name

score_challenger
score_opponent

status
```

---

## Status eines Spiels

Mögliche Werte:

```text
VALID
INVALID
```

---

# Spiel-IDs

Jedes Spiel erhält eine globale eindeutige Spiel-ID.

Beispiel:

```text
G000001
G000002
G000003
```

Die Spiel-ID wird niemals erneut vergeben.

Sie dient insbesondere dazu, Spiele nachträglich als INVALID zu markieren.

---

# Klassenmodell

## Game

Verantwortung:

- Repräsentiert ein einzelnes Spiel

Methoden:

```python
is_valid()
invalidate()
```

---

## Series

Verantwortung:

- Verwaltung einer Serie

Methoden:

```python
add_game()

invalidate_game()

current_score()

games_played()

games_remaining()

is_finished()

winner()

history()
```

---

## SeriesManager

Verantwortung:

- Laden und Speichern aller Serien
- Vergabe von Spiel-IDs
- Verwaltung von Archivdateien

Methoden:

```python
create_series()

get_series()

save_series()

load_series()

close_series()

list_active_series()

list_archived_series()
```

---

# Telegram-Befehle

## Serie anlegen

Mit Namen:

```text
/serie Wintermeisterschaft @Christian @Marc 77 31.12.2027
```

Ohne Namen:

```text
/serie @Christian @Marc 77 31.12.2027
```

Parameter:

```text
[optional] Serienname
Teilnehmer 1
Teilnehmer 2
Maximale Spiele
Enddatum
```

---

## Spiel erfassen

Langform:

```text
/spiel @Christian @Marc 1 0
```

```text
/spiel @Christian @Marc 2 0
```

```text
/spiel @Christian @Marc 0 1
```

```text
/spiel @Christian @Marc 0 2
```

Dabei wird automatisch die aktive Serie dieser beiden Teilnehmer verwendet.

---

Kurzform:

```text
/spiel @Christian @Marc 1
```

entspricht:

```text
/spiel @Christian @Marc 1 0
```

---

```text
/spiel @Christian @Marc 2
```

entspricht:

```text
/spiel @Christian @Marc 2 0
```

---

## Serienstand

```text
/stand @Christian @Marc
```

Der Bot ermittelt automatisch die aktive Serie.

---

## Historie

```text
/history @Christian @Marc
```

Zeigt die Historie der aktiven Serie.

---

## Spiel invalidieren

```text
/ungueltig G000017
```

Folgen:

- Spiel bleibt erhalten
- Historie bleibt erhalten
- Punkte werden nicht gewertet
- Spiel zählt nicht für die Anzahl der gewerteten Spiele

---

## Aktive Serien

```text
/serien
```

Zeigt alle aktuell laufenden Serien.

---

# Validierungsregeln

## Beim Anlegen einer Serie

Prüfen:

- genau zwei Teilnehmer angegeben
- Teilnehmer unterschiedlich
- gültiges Datum
- Datum liegt in der Zukunft
- maximale Spielanzahl > 0
- keine aktive Serie zwischen denselben Teilnehmern vorhanden

---

## Beim Erfassen eines Spiels

Prüfen:

- aktive Serie vorhanden
- Serie nicht beendet
- beide Teilnehmer gehören zur Serie
- Ergebnis gültig

Erlaubte Ergebnisse:

```text
1 0
0 1
2 0
0 2
```

Alle anderen Ergebnisse werden abgelehnt.

---
## Technische Rahmenbedingungen

- Umsetzung auf dem vorhandenen Raspberry Pi mit Python 2.7.
- Telegram-Anbindung über die bereits vorhandene Bibliothek `telepot`.
- Keine zusätzlichen Python-Pakete oder Systemanpassungen erforderlich.
- Persistierung der Daten in JSON-Dateien über das Python-Standardmodul `json`.
- Entwicklung in Visual Studio Code unter Windows.
- Speicherung und Ausführung der Dateien direkt auf dem Raspberry Pi.
- Tests und Administration über SSH.

## Technische Entscheidung

Der Wurfspiel-Bot wird mit Python 2.7 umgesetzt und verwendet die bestehende `telepot`-Installation für die Telegram-Anbindung. Die Daten werden in JSON-Dateien gespeichert. Dadurch kann die vorhandene Systemumgebung unverändert weiterverwendet werden und es sind keine zusätzlichen Installationen erforderlich.

---

# Version 1 (MVP)

Version 1 umfasst:

- Telegram-Bot
- JSON-Dateien
- aktive Serien
- Archivierung abgeschlossener Serien
- Serienanlage
- Spielerfassung
- Historie
- Punktestände
- INVALID-Markierung
- automatische Serienbeendigung
- Konfiguration per INI-Datei

Nicht Bestandteil von Version 1:

- Weboberfläche
- ELO-Ranking
- Grafiken
- Statistiken
- Rechtekonzept
- Mehrsprachigkeit