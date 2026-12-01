# Throwgame – Besserer Werfer

Eigenständiger Telegram-Bot in Docker. Python und Telegram-Bibliotheken müssen
nicht auf dem Raspberry Pi installiert sein; dessen vorhandene Python-Versionen
werden nicht verwendet. Konfiguration und Bot-Token liegen in einer INI-Datei.
Es gibt keine `.env`-Datei und der Bot benötigt keine Environment-Variablen.

Der Container verwendet das aktuelle stabile Python-3.15-Image und
`python-telegram-bot[job-queue]` aus `requirements.txt`. Die Paketversion ist
nicht festgeschrieben; beim Image-Build wird die dann aktuelle Version
installiert. Die Telegram-Anbindung erfolgt per Polling; es sind keine offenen
Ports oder eingehenden Webhooks nötig.

`pip` wird nur während des Docker-Image-Builds im Container verwendet. Auf dem
Raspberry Pi selbst muss `pip` nicht installiert sein.

**Host-Hinweis:** Das aktuelle Zielsystem (Raspbian 10 Buster, 32-Bit ARMv7,
Kernel 5.10) blockiert mit seinem Docker-Standard-Seccomp-Profil einen vom
Python-Runtime benötigten Systemaufruf. Deshalb ist die unten beschriebene
Seccomp-Ausnahme als Übergangslösung aktiviert. Ein aktuelles, gewartetes
Raspberry-Pi-OS ist die sicherere und empfohlene Dauerlösung.

## Voraussetzungen

- Docker Engine (die Host-Version 26.1.4 ist ausreichend)
- Docker Buildx (`docker buildx version`)
- Ein Telegram-Bot-Token von `@BotFather`
- Ein aktuelles, gewartetes Raspberry-Pi-OS; 64 Bit wird empfohlen

Docker Compose ist optional. Der Bot kann auch direkt mit `docker run`
gestartet werden.

Das Python-Basisimage lässt sich auf dem aktuellen Buster-Host nur als
Diagnosetest mit deaktiviertem Seccomp prüfen (nicht als Dauerbetrieb):

```sh
docker run --rm --security-opt seccomp=unconfined \
  python:3.15-slim python -c "import logging; print('Python ok')"
```

## Konfiguration und Start ohne Docker Compose

Im Verzeichnis `throwgame`:

1. Konfigurationsdatei anlegen und Token eintragen:

   ```sh
   cp config.ini.example config.ini
   nano config.ini
   chmod 600 config.ini
   ```

   Die Datei enthält:

   ```ini
   [telegram]
   bot_token = DEIN_TELEGRAM_BOT_TOKEN

   [system]
   data_dir = /app/data
   log_level = INFO
   ```

   `config.ini` bleibt auf dem Host, wird nicht ins Image kopiert und im
   Container nur lesend unter `/app/config.ini` eingebunden.

2. Einen Buildx-Builder erstellen, der den benötigten BuildKit-Schritt
   freigibt, und das Image bauen:

   ```sh
   docker buildx create --name throwgame-builder --driver docker-container \
     --buildkitd-flags '--allow-insecure-entitlement security.insecure' --use
   docker buildx inspect --bootstrap
   docker buildx build --allow security.insecure --load \
     --build-arg BOT_UID="$(id -u)" -t throwgame:latest .
   docker volume create throwgame-data
   ```

   Der normale Aufruf `docker build` reicht hier nicht aus, da BuildKit die
   unsichere Berechtigung ausdrücklich freischalten muss.

3. Container starten:

   ```sh
   docker run -d \
     --name throwgame-bot \
     --restart unless-stopped \
     --init \
     --security-opt seccomp=unconfined \
     --mount type=bind,source="$(pwd)/config.ini",target=/app/config.ini,readonly \
     --mount type=volume,source=throwgame-data,target=/app/data \
     throwgame:latest
   ```

4. Status und Logs prüfen:

   ```sh
   docker ps
   docker logs -f throwgame-bot
   ```

Der Bot läuft im Container als unprivilegierter Benutzer. Beim direkten Build
wird dessen UID mit `id -u` an den Raspberry-Pi-Benutzer angepasst; Compose
verwendet standardmäßig UID `1000`. Falls `id -u` auf dem Pi einen anderen Wert
ausgibt, passe in `docker-compose.yml` `build.args.BOT_UID` entsprechend an.
So kann `config.ini` den Modus `600` behalten und der Bot sie trotzdem lesen.
Seine JSON-Dateien
liegen im persistenten Docker-Volume `throwgame-data` unter `/app/data`; ein
Host-Verzeichnis mit speziellen Dateirechten ist nicht erforderlich.

## Sicherheit und Seccomp

Seccomp ist ein Linux-Filter für Systemaufrufe. Docker verwendet ihn
standardmäßig, um bestimmte Kernel-Funktionen für Container zu sperren.
`seccomp=unconfined` schaltet diesen Filter für den Bot-Container aus. Es
bedeutet **nicht**, dass der Container als Root läuft oder automatisch Zugriff
auf alle Host-Dateien erhält: Der Bot läuft weiterhin als Benutzer `botuser`,
in seinen Docker-Namensräumen und hat nur die eingebundenen Dateien und Volumes.

Der Bot veröffentlicht keinen Port und verwendet Telegram-Polling. Dadurch kann
kein beliebiger Internet-Client direkt eine Verbindung zu einem Bot-Port auf
dem Raspberry Pi aufbauen. Der Bot baut aber ausgehend Verbindungen zu Telegram
auf und verarbeitet darüber Telegram-Updates. Ein Fehler im Bot oder in einer
Abhängigkeit bleibt daher ein möglicher Angriffsweg.

Die Risiken der Seccomp-Ausnahme sind:

- Ein kompromittierter Bot-Prozess kann mehr Systemaufrufe verwenden. Das
  erweitert die Möglichkeiten, eine Schwachstelle im gemeinsam genutzten
  Host-Kernel auszunutzen und aus dem Container auszubrechen.
- Ein kompromittierter Bot kann auf das Daten-Volume zugreifen und den
  Telegram-Token lesen, den der Prozess zur Laufzeit benötigt. Die
  schreibgeschützte Einbindung verhindert Änderungen an `config.ini`, nicht
  deren Lesen durch den Bot.
- Beim Image-Build läuft `pip install` mit `security.insecure`. Eine
  kompromittierte Paketveröffentlichung hätte dadurch mehr Möglichkeiten, die
  Build-Umgebung anzugreifen. `config.ini` und das Daten-Volume sind in diesem
  Build-Schritt nicht eingebunden.

Die Ausnahme gilt nur für den Bot-Container und den Paketinstallationsschritt,
nicht für andere Container auf dem Host. `docker-compose.yml` aktiviert sie
über `security_opt`; der direkte `docker run`-Befehl enthält die entsprechende
Option ebenfalls.

Nach einem Host-Update sollte zuerst der Standardtest ohne Seccomp-Ausnahme
funktionieren:

```sh
docker run --rm python:3.15-slim \
  python -c "import logging; print('Python ok')"
```

Dann können `RUN --security=insecure`, die Buildx-Entitlements und
`seccomp=unconfined` wieder entfernt werden. Bis dahin ist die Ausnahme eine
bewusste Abwägung: keine eingehenden Ports, aber weniger Schutz vor
Kernel-Angriffen bei einer Kompromittierung.

## Optional: Docker Compose

Falls das Compose-Plugin installiert ist, erstelle denselben Buildx-Builder wie
oben und verwende dieselbe `config.ini`:

```sh
docker compose up -d --build
docker compose logs -f bot
```

Beenden: `docker compose down`. Das persistente Volume bleibt erhalten; **nicht**
`docker compose down -v` verwenden, wenn die Daten behalten werden sollen.

Für Updates mit Compose:

```sh
docker compose up -d --build
```

## Code-Update per `docker run`

Die folgenden Befehle im Projektverzeichnis ausführen, in dem `Dockerfile` und
`config.ini` liegen. Das Image wird zuerst neu gebaut, sodass der bisher laufende
Bot bei einem fehlgeschlagenen Build weiterläuft. Danach wird der alte Container
ersetzt:

```sh
docker buildx build --allow security.insecure --load \
  --build-arg BOT_UID="$(id -u)" \
  -t throwgame:latest .

docker stop throwgame-bot
docker rm throwgame-bot

docker run -d \
  --name throwgame-bot \
  --restart unless-stopped \
  --init \
  --security-opt seccomp=unconfined \
  --mount type=bind,source="$(pwd)/config.ini",target=/app/config.ini,readonly \
  --mount type=volume,source=throwgame-data,target=/app/data \
  throwgame:latest
```

Das Docker-Volume `throwgame-data` bleibt beim Entfernen des Containers erhalten.
Es nicht mit `docker volume rm` löschen, wenn die Seriendaten behalten werden
sollen.

## Spielerregistrierung

Jeder Teilnehmer muss den Bot einmal mit `/start` registrieren. Dabei speichert
der Bot die Telegram-ID; ein Username im Profil ist nicht erforderlich.

Serien werden in einer gemeinsamen Gruppe angelegt. Tippe bei den
Teilnehmern `@` und wähle die Gruppenmitglieder aus der Telegram-
Vorschlagsliste aus. Bei einem Nutzer ohne Username liefert Telegram eine
Erwähnung mit seiner User-ID, die der Bot direkt zuordnet. Bei Nutzern mit
Username wird die registrierte Username-Zuordnung verwendet. Ein Anzeigename,
der nur als Klartext getippt wird, kann nicht eindeutig aufgelöst werden.
Der Bot fragt die Gruppenmitgliedschaft nicht separat bei Telegram ab. Wähle
deshalb nur tatsächliche Gruppenmitglieder aus der Vorschlagsliste aus.

Auch `/spiel` muss in der Gruppe erfolgen, in der die Serie angelegt wurde.
So sehen die Teilnehmer die Spielerfassung und die Abschlussnachrichten.

## Befehle

```text
/serie [Serienname] <Spieler-Erwähnung1> <Spieler-Erwähnung2> <MaxSpiele> <TT.MM.JJJJ>
/spiel <Spieler-Erwähnung1> <Spieler-Erwähnung2> <Punkte1> [Punkte2] [Beschreibung]
/stand <Spieler-Erwähnung1> <Spieler-Erwähnung2>
/stand <Serienname>
/history <Spieler-Erwähnung1> <Spieler-Erwähnung2>
/history <Serienname>
/ungueltig G000017
/serien
```

`/spiel @Christian @Marc 2` entspricht `2:0`. Zulässige Ergebnisse sind
ausschließlich `1:0`, `0:1`, `2:0` und `0:2`. Ein Spiel zählt nur im Status
`VALID`. Die Markierung `INVALID` erhält das Spiel in der Historie, nimmt es
aber aus Punktestand und Spielanzahl heraus.

Nach den Punkten kann optional eine kurze Beschreibung mit beliebigem Text
angegeben werden. Der Text darf mehrere Wörter umfassen und wird gespeichert
und in der Spielhistorie angezeigt:

```text
/spiel @Christian @Marc 2 0 Spannendes Spiel bis zum letzten Wurf
/spiel @Christian @Marc 2 Starker Wurf zum Abschluss
/spiel @Christian @Marc 2 -- 1. Wurf entscheidet
```

Beginnt die Beschreibung mit einer Zahl, die wie ein zweiter Punktwert aussieht,
trennt `--` sie eindeutig vom Ergebnis.

Wenn die Serie durch das letzte gewertete Spiel endet, erhält der Chat eine
separate Siegerehrung und eine Statistik mit Endstand, gewonnenen Einzelspielen
sowie der Anzahl gewerteter und ungültiger Spiele.

Serien werden nach Erreichen der maximalen Anzahl gewerteter Spiele oder zum
Ablauf des Enddatums beendet und archiviert. Das Enddatum gilt einschließlich
des gesamten Kalendertags in der Zeitzone `Europe/Berlin`; die Deadline ist
00:00 Uhr am Beginn des Folgetags. Beim Anlegen wird die Telegram-Chat-ID des
Chats gespeichert. Zur Deadline prüft eine tägliche Hintergrundaufgabe den
Ablauf; beim Botstart gibt es zusätzlich eine einmalige Prüfung. Der Bot sendet
die Siegerehrung beziehungsweise Unentschieden-Nachricht und die Statistik in
zwei Nachrichten an den gespeicherten Chat.
Zwischen demselben Teilnehmerpaar ist höchstens eine aktive Serie zulässig.
Seriennamen sind global eindeutig; ohne Namen wird automatisch ein freier Name
vergeben.

Aktive Serien, die vor dieser Änderung angelegt wurden, enthalten noch keine
Chat-ID. Sie werden bei Ablauf weiterhin archiviert, können aber nicht
automatisch im Chat angekündigt werden.

## Daten und Tests

- `/app/data/players.json`: registrierte Telegram-IDs und Username-Aliase
- `/app/data/game_counter.json`: persistenter Zähler für globale Spiel-IDs
- `/app/data/series/`: aktive Serien
- `/app/data/archive/`: abgeschlossene Serien

Diese Dateien liegen im Docker-Volume `throwgame-data`. Für eine Sicherung den
Container kurz stoppen und das Datenverzeichnis aus dem Container kopieren:

```sh
docker stop throwgame-bot
docker cp throwgame-bot:/app/data ./throwgame-data-backup
docker start throwgame-bot
```

Die Tests benötigen keine Telegram-Verbindung. Auf einem Entwicklungsrechner
mit aktuellem Python:

```sh
cd src
python -m unittest discover -s ../tests -v
```

Windows PowerShell:

```powershell
Set-Location .\src
python -m unittest discover -s ..\tests -v
```
