# Besserer Werfer

## Ziel des Spiels

Zwei Spieler treten über eine Serie von Spielen gegeneinander an.

Während der Serie sammeln die Spieler Punkte. Sobald die Serie endet, gewinnt der Spieler mit den meisten Punkten den Titel:

**„Besserer Werfer“**

Eine Serie wird immer zwischen genau zwei Spielern ausgetragen.

Zwischen denselben Spielern können mehrere Serien existieren, sofern diese unterschiedliche Seriennamen besitzen.

---

# Spielregeln

## Herausforderung

Ein Spieler fordert einen anderen Spieler heraus.

Für jedes Spiel werden festgehalten:

- Herausforderer
- Gegner
- Ergebnis
- Zeitpunkt des Spiels
- Eindeutige Spiel-ID

---

## Punkte

Ein Spiel ist standardmäßig 1 Punkt wert.

Der Herausgeforderte kann den Einsatz vor dem Spiel auf 2 Punkte erhöhen.

Dadurch kann ein Spiel entweder 1 oder 2 Punkte wert sein.

Die Punkte erhält ausschließlich der Gewinner des Spiels.

---

## Gültige Ergebnisse

Erlaubt sind ausschließlich folgende Ergebnisse:

```text
1 0
0 1
2 0
0 2
```

Bedeutung:

```text
1 0
```

Herausforderer gewinnt 1 Punkt.

```text
2 0
```

Herausforderer gewinnt 2 Punkte.

```text
0 1
```

Gegner gewinnt 1 Punkt.

```text
0 2
```

Gegner gewinnt 2 Punkte.

---

## Ungültige Ergebnisse

Folgende Ergebnisse sind nicht zulässig:

```text
0 0
1 1
2 2
1 2
2 1
3 0
0 3
```

Der Bot muss solche Eingaben ablehnen.

---

# Serienregeln

## Serienanlage

Vor dem ersten Spiel muss eine Serie angelegt werden.

Dabei müssen folgende Informationen angegeben werden:

- Teilnehmer 1 (Telegram-Erwähnung aus der Vorschlagsliste)
- Teilnehmer 2 (Telegram-Erwähnung aus der Vorschlagsliste)
- Maximale Anzahl gewerteter Spiele
- Enddatum der Serie
- Optionaler Serienname

Die Serie muss in einer Gruppe angelegt werden, in der beide Teilnehmer
Mitglied sind. Die Teilnehmer werden durch Auswahl aus der Telegram-
Vorschlagsliste ausgewählt, die sich beim Tippen von `@` öffnet. Das Eintippen
eines Anzeigenamens als Klartext reicht nicht aus.
Der Bot prüft die Gruppenmitgliedschaft nicht separat über die Telegram-API;
es wird vorausgesetzt, dass nur Gruppenmitglieder aus der Vorschlagsliste
ausgewählt werden.

Ohne bestehende Serie können keine Spiele eingetragen werden.

---

## Teilnehmer

Eine Serie besteht aus genau zwei Teilnehmern.

Die Teilnehmer müssen bei der Erstellung der Serie über echte Telegram-
Erwähnungen angegeben werden. Telegram-Erwähnungen ohne Username enthalten die
Telegram-User-ID und werden darüber aufgelöst. Bei Erwähnungen mit Username
verwendet der Bot den registrierten Username.

Beispiel:

```text
@Christian
@Marc
```

Dadurch kann der Bot die Teilnehmer eindeutig identifizieren, auch wenn sie
keinen Username in ihrem Telegram-Profil gesetzt haben. Beide Teilnehmer müssen
vorher mit `/start` beim Bot registriert sein.

---

## Serienname

Zusätzlich kann ein freier Serienname vergeben werden.

Der Serienname ist optional.

Beispiele:

```text
Wintermeisterschaft
```

```text
Kellerduell2027
```

Regeln:

- optional
- keine Leerzeichen erlaubt
- innerhalb aller Serien eindeutig
- nach der Erstellung nicht mehr änderbar

Wird kein Serienname angegeben, vergibt der Bot automatisch einen eindeutigen Namen.

---

## Endbedingungen einer Serie

Beim Erstellen einer Serie müssen beide folgenden Werte angegeben werden:

- maximale Anzahl gewerteter Spiele
- Enddatum

Eine Serie endet automatisch, sobald die erste der beiden Bedingungen erfüllt ist.

### Bedingung 1: Maximale Spielanzahl

Beispiel:

```text
77 Spiele
```

Sobald diese Anzahl an gewerteten Spielen erreicht wurde, endet die Serie.

Spiele mit dem Status `INVALID` zählen dabei nicht mit.

### Bedingung 2: Enddatum

Beispiel:

```text
31.12.2027
```

Das Enddatum gilt einschließlich des gesamten Kalendertags in der Zeitzone
Europe/Berlin. Die Serie endet um 00:00 Uhr Berlin-Zeit am Beginn des
Folgetags.

Nach Serienende dürfen keine weiteren Spiele mehr eingetragen werden.

Beim Anlegen einer Serie speichert der Bot zusätzlich die Telegram-Chat-ID des
Chats, in dem `/serie` ausgeführt wurde. Erreicht das Enddatum, sendet die
Hintergrundaufgabe in diesen Chat dieselbe Sieger- beziehungsweise
Unentschieden-Nachricht und die Serienstatistik wie beim Erreichen der maximalen
Spielanzahl. Die beiden Nachrichten werden separat gesendet.

### Maßgeblich ist die zuerst erreichte Bedingung

Beispiele:

- Die maximale Spielanzahl wird vor dem Enddatum erreicht → Serie endet sofort.
- Das Enddatum wird vor Erreichen der maximalen Spielanzahl erreicht → Serie endet zum Enddatum.

---

## Gewinner der Serie

Nach Serienende gewinnt der Spieler mit den meisten Punkten den Titel:

```text
Besserer Werfer
```

für diese Serie.

---

## Unveränderlichkeit

Nach erfolgreicher Erstellung einer Serie dürfen folgende Eigenschaften nicht mehr verändert werden:

- Teilnehmer
- Serienname
- Maximale Spielanzahl
- Enddatum
- Telegram-Chat-ID des Erstellungschats

Dadurch bleiben die Rahmenbedingungen der Serie dauerhaft nachvollziehbar.

---

# Bedienung des Bots

## Serie anlegen

Die genaue Syntax wird in der technischen Spezifikation festgelegt.

Bei der Erstellung müssen mindestens folgende Informationen übergeben werden:

- Teilnehmer 1
- Teilnehmer 2
- maximale Spielanzahl
- Enddatum

Optional:

- Serienname

---

## Spiel eintragen

Vollständige Schreibweise:

```text
/spiel Herausforderer Gegner Punkte_Herausforderer Punkte_Gegner [Beschreibung]
```

Nach den Punkten kann optional eine beliebig formulierte kurze Beschreibung
angegeben werden. Sie kann aus mehreren Wörtern bestehen.

```text
/spiel @Christian @Marc 1 0 Spannendes Spiel bis zum letzten Wurf
```

Die Beschreibung wird zusammen mit Ergebnis und Spiel-ID gespeichert und bei
jeder Ausgabe der Serienhistorie angezeigt. Ohne Beschreibung bleibt das Feld
leer. Die Kurzschreibweise mit nur einem Punktwert ist ebenfalls möglich; eine
danach angegebene Beschreibung wird genauso gespeichert.
Beginnt die Beschreibung mit einer Zahl, die als zweiter Punktwert gelesen
werden könnte, trennt `--` die Punkte eindeutig von der Beschreibung.

---

## Kurzschreibweise

Wenn der Gegner keine Punkte erhält, darf die abschließende Null weggelassen werden.

Beispiele:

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

Auch eine Beschreibung kann direkt an die Kurzschreibweise angehängt werden:

```text
/spiel @Christian @Marc 2 Starker Wurf zum Abschluss
```

---

## Serienstand anzeigen

```text
/stand <Serie>
```

Der Bot zeigt den aktuellen Stand der Serie an.

---

## Serienhistorie anzeigen

```text
/history <Serie>
```

Der Bot zeigt die Historie der Serie an.
Für jedes Spiel werden Ergebnis, Status und – falls angegeben – auch die
gespeicherte Beschreibung ausgegeben.

---

## Spiel aus der Wertung nehmen

Jedes Spiel besitzt eine eindeutige Spiel-ID.

Ein Spiel darf nachträglich nicht gelöscht werden.

Stattdessen kann es anhand seiner ID aus der Wertung genommen werden.

Beispiel:

```text
/ungueltig 4711
```

Die endgültige Befehlsbezeichnung wird in der technischen Spezifikation festgelegt.

---

# Anforderungen an das System

Das System muss für jedes Spiel automatisch erfassen:

- eindeutige Spiel-ID
- Zeitpunkt der Erfassung
- Herausforderer
- Gegner
- Ergebnis
- Zugehörige Serie
- Status des Spiels

Diese Informationen werden automatisch durch das System verwaltet und müssen nicht vom Benutzer eingegeben werden.

---

# Status eines Spiels

Jedes Spiel besitzt genau einen Status.

Mögliche Status:

```text
VALID
INVALID
```

---

## VALID

Das Spiel wird normal gewertet.

- Punkte zählen für die Serie.
- Das Spiel zählt für die Anzahl der gewerteten Spiele.

---

## INVALID

Das Spiel bleibt dauerhaft in der Historie erhalten.

- Punkte zählen nicht für die Serie.
- Das Spiel zählt nicht für die Anzahl der gewerteten Spiele.
- Das Spiel bleibt sichtbar und nachvollziehbar.
- Das Spiel kann weiterhin über seine Spiel-ID referenziert werden.

---

# Grundsätze

- Eine Serie besteht aus genau zwei Teilnehmern.
- Vor dem ersten Spiel muss eine Serie angelegt werden.
- Jede Serie besitzt eine maximale Spielanzahl und ein Enddatum.
- Eine Serie endet, sobald die erste Endbedingung erreicht wird.
- Nach Serienende dürfen keine weiteren Spiele erfasst werden.
- Nur gültige Ergebnisse dürfen gespeichert werden.
- Jedes Spiel muss über seine Spiel-ID eindeutig identifizierbar sein.
- Jedes Spiel muss einzeln auswertbar sein.
- Kein Spiel darf gelöscht werden.
- Spiele können nachträglich als INVALID markiert werden.
- Die Historie einer Serie muss jederzeit vollständig nachvollziehbar bleiben.
- Der aktuelle Stand einer Serie muss jederzeit abrufbar sein.
- Die Historie aller Spiele einer Serie muss jederzeit abrufbar sein.
- Für Ranglisten, Punktestände und die Ermittlung des Seriengewinners werden ausschließlich Spiele mit dem Status VALID berücksichtigt.