<div align="center">

# ensp-labdesk

**Erstelle aus einer Aufgabe oder Skizze ein eNSP-Labor, prüfe die Erreichbarkeit und erhalte einen Bericht für die Offline-Nutzung.**

[Englisch](README.md) · [Chinesisch (vereinfacht)](README.zh-CN.md) · [Spanisch](README.es.md) · [Japanisch](README.ja.md) · **Deutsch** · [Portugiesisch (Brasilien)](README.pt-BR.md)

![Python](https://img.shields.io/badge/python-3.10%2B-3776AB)
![Platform](https://img.shields.io/badge/platform-Windows-0078D4)
![eNSP](https://img.shields.io/badge/eNSP-1.2-red)
![MCP](https://img.shields.io/badge/MCP-stdio-black)

[Schnellstart](#schnellstart) · [Erstes Labor](#erstes-labor) · [Ablauf](#ablauf) · [Bericht lesen](#bericht-lesen) · [Werkzeugreferenz](#werkzeugreferenz) · [Fehlerbehebung](#fehlerbehebung)

</div>

ensp-labdesk ist ein lokaler MCP-Server für Windows. Gib deinem Agenten die Aufgabenstellung oder einen Screenshot des Netzplans. Er erstellt einen Entwurf, den du im Browser überprüfen kannst. **Erst wenn du Geräte, Ports und Adressen freigegeben hast, darf der Agent das Projekt anlegen oder ändern.**

![Beispielbericht mit den Netzen von Zentrale und Filiale, der Topologieprüfung und zwei Ping-Tests](docs/images/report-overview-de.png)

*Beide Abbildungen zeigen Beispieldaten und eine deutsche Übersetzung der chinesischen Oberfläche. Im Bericht kannst du ein Gerät auswählen, um Änderungen zu sehen, oder eine Verbindung, um beide Endpunkte zu prüfen.*

## Schnellstart

### Voraussetzungen

- Verwende einen interaktiven Windows-Desktop mit Standardbrowser. Erforderlich sind Windows 8.1 oder höher und Python ab 3.10. Die Installationsbefehle setzen Git voraus.
- Installiere eNSP und suche `eNSP_Client.exe`. Für Entwicklung und Tests kam **eNSP 1.2.00.510** zum Einsatz.
- Das Beispiel mit zwei Routern, WLAN-Geräte und einige Firewalls benötigen eine kompatible VirtualBox-Version und passende Geräteabbilder. Installiere diese separat und prüfe, ob sich die Geräte in eNSP manuell starten lassen.

### Installation

Öffne PowerShell im übergeordneten Verzeichnis des Projekts. Die Beispiele verwenden `D:\agent`.

```powershell
git clone https://github.com/BovidJang/ensp-labdesk.git
Set-Location ensp-labdesk
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
```

Lege `D:\agent` als Arbeitsverzeichnis des Agenten fest. Die Verzeichnisse `ensp-labdesk` und `labs` müssen nebeneinander liegen. Keines darf das andere enthalten.

### Agenten verbinden

Unterstützt dein Client `mcpServers`, ergänze seine bestehende Konfiguration um den folgenden Eintrag. Passe `command`, `ENSP_HOME` und `ENSP_WORKSPACE` an deine Pfade an. Trage bei anderen stdio-Clients dieselbe ausführbare Datei, dieselben Argumente und Umgebungsvariablen ein.

```json
{
  "mcpServers": {
    "ensp-labdesk": {
      "command": "D:\\agent\\ensp-labdesk\\.venv\\Scripts\\python.exe",
      "args": ["-B", "-m", "ensp_labdesk"],
      "env": {
        "ENSP_HOME": "D:\\eNSP",
        "ENSP_WORKSPACE": "D:\\agent\\labs"
      }
    }
  }
}
```

Lade den MCP-Server im Client neu und bitte den Agenten, die Verbindung zu prüfen, ohne ein Labor zu starten.

> Rufe ensp_status und list_models auf. Sag mir, ob eNSP gefunden wurde, wo die Labore gespeichert werden und ob AR2220 verfügbar ist.

Prüfe, ob `installed=true` gilt, `workspace` auf das richtige Verzeichnis `labs` zeigt und `AR2220` in der Liste steht. Bei geschlossenem eNSP ist `running=false` in Ordnung.

<details>
<summary>Umgebungsvariablen und manueller Starttest</summary>

| Variable | Einstellung |
| --- | --- |
| `ENSP_HOME` | Verzeichnis mit `eNSP_Client.exe`. Es wird zum Auffinden und Starten des Simulators benötigt. |
| `ENSP_WORKSPACE` | Verwende möglichst einen absoluten Pfad. Standard ist `labs` im Startverzeichnis oder neben dem Repository, wenn der Start darin erfolgt. Heißt das Startverzeichnis bereits `labs`, wird es direkt verwendet. |
| `VBOX_MANAGE` | Optionaler vollständiger Pfad zu `VBoxManage.exe`. Der Server prüft auch die VirtualBox-Einträge in der Registrierung und den Standardpfad unter `Program Files`. |
| `ENSP_START_XY` | Optionale Koordinaten `x,y` der Startschaltfläche ab der linken oberen Ecke des äußeren Fensterrahmens. Ohne Angabe erfolgt die Erkennung automatisch. |

Führe `.\.venv\Scripts\python.exe -B -m ensp_labdesk` im Stammverzeichnis des Repositorys aus. Der stdio-Server wartet auf Eingaben des Clients und zeigt dabei möglicherweise nichts an. Beende den manuellen Test mit `Ctrl+C` und prüfe die Verbindung im Client.

</details>

## Erstes Labor

Sende deinem Agenten die folgende Aufgabe.

> Erstelle in eNSP ein Labor namens two-routers. Verbinde zwei Router vom Typ AR2220, AR1 und AR2, jeweils über GE0/0/0.
> Weise AR1 die Adresse 10.0.0.1/30 und AR2 die Adresse 10.0.0.2/30 zu.
> Zeige mir den Entwurf, den Plan und die Annahmen. Öffne die Prüfseite und warte auf meine Freigabe. Erinnere mich vor dem Neuladen von eNSP ans Speichern und frage, ob du das alte Fenster schließen darfst.
> Prüfe per Ping beide Richtungen zwischen AR1 und AR2. Vergleiche die tatsächliche Topologie mit dem Plan und gib mir einen offline lesbaren HTML-Bericht mit beiden Ergebnissen.

![Schreibgeschützte Vorschau mit beiden GE0/0/0-Ports, den geplanten Adressen und den Ping-Tests](docs/images/topology-preview-de.png)

*Rote Punkte markieren geplante Ports. Der Link im Chat öffnet eine schreibgeschützte Vorschau. Deine Entscheidung gibst du auf der separaten Prüfseite ab, die der Agent im Browser öffnet.*

1. **Entwurf prüfen.** Kontrolliere die Ports und IP-Adressen beider Seiten. Für Änderungen wählst du unten die linke Schaltfläche und beschreibst den Änderungswunsch im Chat. Zur Freigabe setzt du das Häkchen, klickst rechts auf die blaue Schaltfläche und informierst den Agenten.
2. **Arbeit speichern.** Beim Neuladen wird eNSP zwangsweise beendet. Ungespeicherte Änderungen gehen verloren. Speichere vor der Zustimmung. Fehlt der Projektname im Fenstertitel, prüfe auch die Zeichenfläche.
3. **Bericht öffnen.** Kontrolliere die statische Prüfung, den Planvergleich und beide Ping-Ergebnisse. Der Beispielpfad lautet `D:\agent\labs\two-routers\two-routers.report.html`. `reportLink` verweist auf eine lokale Datei. Kopiere die HTML-Datei für die Weitergabe an andere Rechner.

## Ablauf

```mermaid
flowchart LR
  A[Aufgabe] --> B[Entwurf] --> C{Freigabe}
  C -->|Ändern| B
  C -->|Bestätigen| D[Aufbau und Prüfung] --> E[Start und Konfiguration] --> F[Tests und Bericht]
```

### So führt der Agent das Labor aus

1. **Plan entwerfen.** Rufe `plan_reference` mit `<Name>.topo`, der vollständigen Aufgabe ohne vertrauliche Daten, einer Zusammenfassung und den Annahmen auf. Es entstehen nur Plan und Vorschau. Übergib anschließend `topo` als `topo_path` und `taskId` als `task_id`.
2. **Prüfung abwarten.** Zeige `previewMarkdown` vollständig im Chat, rufe `plan_review` auf und warte auf die Rückmeldung. Keine stellvertretenden Klicks, simulierten Freigaben oder wiederholten Statusabfragen. Das Anlegen und Ändern des Projekts, der Gerätestart, die Konfiguration, Tests und Berichte erfordern eine vorherige Freigabe.
3. **Version bestätigen.** Prüfe nach der Rückmeldung mit `task_status`, ob `reviewStatus=approved` gilt. Verwende für neue Pläne der aktuellen Sitzung `plan_confirm(accepted=true)`. Frage bei Ablehnung nach den gewünschten Änderungen und lege den überarbeiteten Entwurf erneut vor.
4. **Topologie aufbauen.** Erstelle ein neues Projekt mit `topo_create` oder bearbeite das vorhandene. Übernimm die freigegebenen Koordinaten und Ports. Prüfe mit `topo_validate` und vergleiche mit `topo_diff`. Dateiänderungen machen die Fensterzuordnung und bisherige Prüfergebnisse ungültig.
5. **Starten und konfigurieren.** Rufe nach Zustimmung zum Schließen des alten Fensters `ensp_reload_topo(confirm_close=true)` auf. Bei `requiresProjectConfirmation=true` muss der Benutzer die Zeichenfläche prüfen, bevor du `confirm_project=true` an `ensp_start_devices` übergibst. Prüfe vor `device_push_config` die Konsolenbereitschaft.
6. **Prüfen und übergeben.** Verwende bei strukturierten Plänen `lab_verify`. Prüfe `ok`, `errorCode` und `verification.passed` einzeln. Behebe Fehler und teste erneut. Erzeuge nach erfolgreicher Prüfung den Bericht mit `write_task_report` und sende `reportLink`.

**Gespeicherten Plan fortsetzen.** Rufe `task_status(refresh_preview=true)` auf, zeige die vollständige Vorschau und öffne erneut die Prüfseite. Warte auf die Rückmeldung und prüfe `reviewStatus=approved` mit `task_status`. Verwende nach einem Serverneustart `task_resume(accepted=true)`, übernimm die neue `taskId`, lade das vorhandene Projekt neu und prüfe es erneut. Beachte `allowedActions` und `recommendedAction`.

## Möglichkeiten und Grenzen

| Bereich | Aufgaben von Agent und Server | Deine Aufgaben |
| --- | --- | --- |
| Netzplan | Der Agent wertet Aufgabe oder Bild aus. Der Server zeichnet den Entwurf, bearbeitet das Projekt und prüft Ports und Adressen. | Prüfe die angenommenen Modelle, Schnittstellen und Subnetze im Browser. |
| Router und Switches | Geräte starten im Hintergrund ohne Mausbewegung. Konfiguration, Speichern und Rückmeldungen laufen über die Konsole. | Lass eNSP geöffnet, ohne es zu minimieren, und schließe blockierende Dialoge. |
| Endgeräte und WLAN | PC, Server, Client und STA unterstützen Adresse, Maske und Gateway. STA lässt sich nur drahtlos verbinden. | Prüfe in Laboren ohne Konsole die Erreichbarkeit manuell. |
| Cloud und Server | Geräte hinzufügen und unterstützte Topologieeigenschaften festlegen. | Ordne Cloud einen physischen Netzwerkadapter zu und richte DNS, HTTP und FTP für Server in eNSP ein. |

`list_models` zeigt Modelle, Schnittstellenbereiche und Konsolenunterstützung.

## Laborverzeichnis

Für eine neue Aufgabe ergibt `two-routers.topo` den Pfad `labs\two-routers\two-routers.topo`. Explizite Unterordner und ältere Projekte ohne Unterordner behalten ihren Speicherort. Nutze `workspace` aus `ensp_status` als Stammverzeichnis sowie die absoluten Pfade `taskDir` und `topo` aus `plan_reference` für die Aufgabe.

| Datei | Inhalt |
| --- | --- |
| `<name>.preview.html` | Schreibgeschützte Offline-Vorschau mit Zoom, Verschieben und Drucken |
| `<name>.plan.json` | Anforderungen, Plan, Annahmen und Bestätigung. Nach einem Neustart ist eine neue Freigabe nötig |
| `<name>.topo` | Bearbeitbares eNSP-Projekt, das nach der Freigabe entsteht |
| `<name>.journal.jsonl` | Topologieänderungen, Starts, Konfigurationen, Befehle und Tests |
| `<name>.report.html` | Eigenständiger Bericht mit eingebetteten Symbolen, Stilen, Skripten und Daten |
| `ui-buttons.json` | Gespeicherte Position der Startschaltfläche und Fenstergröße für den Betrieb über Fensternachrichten |

**Speichere alle Labordateien im jeweiligen `taskDir`.** Bearbeite Bilder vor dem ersten Aufruf unter `labs\<Name>\`. Die Regel umfasst Screenshots, Ausschnitte, Skripte, Konfigurationen, Netzwerkbrücken, Protokolle, temporäre Abhängigkeiten und Caches. Starte Hilfsprogramme im Aufgabenverzeichnis mit `python -B`. Halte Labordateien aus dem MCP-Repository, `.tmp` und `.venv` heraus. Installiere keine Laborabhängigkeiten in der MCP-Umgebung. Der Server blockiert Schreibzugriffe außerhalb des Laborverzeichnisses und über umleitende Dateiverknüpfungen. Der Agent muss diese Grenzen auch bei externen Befehlen einhalten.

### Bericht lesen

- **Übersicht.** Prüfe bestandene und offene Tests, letzte Verbindungen, Probleme und die ursprüngliche Aufgabe. Verlinkte Ergebnisse führen zu den Prüfungen des Geräts.
- **Netzplan.** Wechsle zwischen Beschriftungen und den ursprünglichen eNSP-Koordinaten. Grün bedeutet, dass die physische Verbindung und das Protokoll aktiv sind. Rot zeigt mindestens einen inaktiven Zustand an, Grau einen unbekannten. Wähle eine Verbindung für Ports, Adressen, VLANs und Quellen beider Endpunkte.
- **Geräte.** Suche nach Namen, IP, VLAN oder Protokoll. Ein Klick zeigt frühere und aktuelle Werte, Befehle, Speicherergebnisse, Konfiguration und Tests. Blaue Markierungen zählen auch fehlgeschlagene Änderungsversuche.

Beim Export gilt standardmäßig `collect_live=true` für das zugeordnete Projekt. Adressen stammen zuerst aus der aktuellen Schnittstellenübersicht, danach aus der laufenden Konfiguration und zuletzt aus erfolgreichen Befehlen. Endgerätedaten stammen aus dem Projekt. Planhinweise und ältere Einträge vor einer Bearbeitung dienen als Hintergrundinformation. Solange das übergebene Projekt unverändert bleibt, liefert `task_status` in der autorisierten Sitzung den Berichtslink erneut.

## Werkzeugreferenz

Klappe die Gruppen auf, um alle 35 Werkzeuge zu sehen. Beachte `allowedActions`, `mustStop` und `requiresUserConfirmation`. Alle Argumente findest du im Client.

<details>
<summary>Umgebung, Freigabe und Wiederherstellung (10 Werkzeuge)</summary>

| Werkzeug | Funktion |
| --- | --- |
| `ensp_status` | Zeigt Laborverzeichnis, Clientpfad, Prozess, Fenster und offene Konsolenports zwischen 2000 und 2099. |
| `list_models` | Listet Modelle, Schnittstellenbereiche und Konsolenunterstützung auf. |
| `plan_reference` | Speichert den Plan und liefert `taskId`, `topo`, `taskDir`, `previewHtml` und `previewMarkdown`. |
| `plan_review` | Öffnet die temporäre lokale Prüfseite im Standardbrowser oder verwendet die vorhandene Seite erneut. |
| `plan_confirm` | Übernimmt die Freigabe für diese Version. `accepted=false` widerruft die Berechtigung. |
| `task_status` | Liest standardmäßig nur den Status. `refresh_preview=true` erneuert allein die Vorschau und lässt Plan, Projekt und Freigabe unverändert. |
| `task_resume` | Vergibt nach Neustart und erneuter Prüfung eine neue Aufgaben-ID und verwirft die alte Fensterzuordnung und Verifizierung. |
| `task_checkpoint` | Sichert die Topologiedatei samt Beschriftungen mit optionalem `title` und liefert `checkpointId`. |
| `task_rollback` | Erstellt nach Zustimmung mit `confirm=true` und `checkpoint_id` eine Sicherung und stellt den gewählten Prüfpunkt wieder her. |
| `task_reset` | Sichert nach Zustimmung mit `confirm=true` das Projekt und legt eine leere Topologie an. Anforderungen und Prüfpunkte bleiben erhalten. |

Prüfpunkte erfassen nur Dateien. Wiederherstellung und Zurücksetzen ändern weder den Arbeitsspeicher der virtuellen Maschinen noch die laufende Konfiguration. Lade anschließend das Projekt neu. Bearbeitungen und Umbenennungen erhalten den Verlauf. Nach Wiederherstellung, Zurücksetzen oder externem Austausch der Projektdatei beginnt ein neuer Verlauf.

</details>

<details>
<summary>Topologie erstellen, bearbeiten und prüfen (13 Werkzeuge)</summary>

| Werkzeug | Funktion |
| --- | --- |
| `topo_create` | Erstellt ein leeres Projekt. Vorhandene Projekte direkt weiterbearbeiten. |
| `topo_add_devices` | Fügt Geräte mit `name`, `model` und optionalen Mittelpunktkoordinaten `x` und `y` hinzu. |
| `topo_connect` | Verbindet `left` und `right`. Für `leftPort` und `rightPort` sind etwa `GE0/0/0`, `GigabitEthernet0/0/0` oder `G0/0/0` zulässig. Ohne Angabe werden freie Ports gewählt. Serielle Ports und Ethernet lassen sich nicht verbinden. |
| `topo_set_terminal` | Aktualisiert ein Endgerät. Masken können als `24` oder `255.255.255.0` angegeben werden. |
| `topo_set_terminals` | Prüft alle Einträge in `terminals` vor dem gemeinsamen Schreiben. |
| `topo_update_device` | Aktualisiert über `name` den Namen mit `new_name`, die Koordinaten oder `terminal`. ID und Verbindungen bleiben erhalten. |
| `topo_disconnect` | Trennt eine eindeutige Verbindung. Parallele Verbindungen über `left_port` und `right_port` unterscheiden. |
| `topo_remove_device` | Entfernt nach Bestätigung mit `name` und `confirm=true` das Gerät und seine Verbindungen. |
| `topo_inspect` | Liest Geräte, Konsolenports, freie Schnittstellenbereiche, Endgeräteeinstellungen und Verbindungen aus der Datei. |
| `topo_validate` | Prüft Geräte, Konsolen, Portbelegung, Verbindungen, Adressen und Gateways. |
| `topo_diff` | Vergleicht das Projekt mit `expected`, dem gespeicherten strukturierten Plan oder einem einfachen Mermaid-Diagramm. |
| `topo_auto_layout` | Ordnet Geräte in Ebenen an. Standardwert ist `columns=4`. |
| `topo_add_label` | Fügt mit `text`, `x` und `y` eine native `txttip`-Beschriftung ein. Ein separates SVG erfordert `export_svg=true`. |

PC, Server, Client und STA unterstützen `ip`, `mask` und `gateway`. Die ersten drei unterstützen auch `dns1`. Nur PC unterstützt `dns2` und `dhcp`. Ausgelassene Felder bleiben erhalten. Eine leere Zeichenfolge löscht eine Adresse, `dhcp=false` deaktiviert die automatische Adressvergabe. Verwende `device_push_config` für Router- und Switch-Schnittstellen.

</details>

<details>
<summary>Geräte starten, abfragen und konfigurieren (6 Werkzeuge)</summary>

| Werkzeug | Funktion |
| --- | --- |
| `ensp_reload_topo` | Schließt mit Erlaubnis den laufenden Client zwangsweise und öffnet das Projekt. Erfordert `confirm_close=true`. |
| `ensp_start_devices` | Startet im Hintergrund mit einer Standardwartezeit von 120 Sekunden. Prüfe `ready`, `allReady`, `failures` und `restarts`. |
| `device_status_batch` | Fragt Konsolen des aktuellen Projekts ab, optional begrenzt durch `targets`. Liest bis zu vier Konsolen gleichzeitig, pro Port nacheinander. |
| `device_exec` | Wählt im freigegebenen und gestarteten Projekt `target` über Gerätenamen oder Konsolenport. Pro Zeile ist nur ein Befehl mit `display`, `dis` oder `return` erlaubt. |
| `device_push_config` | Wechselt in die Systemansicht, führt Befehle nacheinander aus und speichert standardmäßig. Lass `system-view`, `return` und `save` weg. Bei Fehlern stoppt der Vorgang. Frühere Befehle können bereits wirksam sein. |
| `device_save_config` | Speichert die laufende Konfiguration ohne erneute Befehlsausführung. |

Mit `start_x=-1` und `start_y=-1` versucht Windows PowerShell zuerst `InvokePattern` der UI Automation. Fehlt eine aufrufbare Schaltfläche, sendet der Server Fensternachrichten direkt an eNSP. Je nach Größe des Clientbereichs nutzt er die bekannte Position oder misst sie neu. Beide Koordinaten oder `ENSP_START_XY` wählen diesen Weg direkt. Bei Zeitüberschreitung oder unklarem UIA-Ergebnis stoppt der Vorgang, um Doppelstarts zu vermeiden.

`startMethod` ist `uia` oder `win32`. `mouse=false` bedeutet, dass die Maus unbewegt blieb. Ein einziges, nicht minimiertes eNSP-Fenster darf von anderen Fenstern verdeckt sein. Die Bereinigung berücksichtigt nur Klone mit bekanntem Namen und passender Geräte-UUID. Vorlagen wie `AR_Base` bleiben unberührt. Bleibt ein Router beim Laden hängen, kann sein eigener Klon einmal neu gestartet werden.

</details>

<details>
<summary>Tests, Verifizierung und Übergabe (6 Werkzeuge)</summary>

| Werkzeug | Funktion |
| --- | --- |
| `device_probe` | Sendet einen Ping an eine IPv4-Adresse im Labor oder liest über `checks` die Werte für `interface`, `route`, `vlan`, `arp` oder `config`. |
| `device_verify` | Prüft ein Gerät mit `ping` oder `expect`. Sucht wörtlich im Ausgabetext nach der Maskierung sensibler Daten. |
| `lab_verify` | Kombiniert statische Prüfung, Planvergleich, geplante und zusätzliche Gerätetests sowie `manual_results`. |
| `lab_snapshot` | Speichert den Zustand als JSON und ein beschriftetes SVG. Mit Erlaubnis erfassen `screenshot=true` und `confirm_capture=true` nur das zugeordnete Fenster. |
| `report_preview` | Liefert HTML ohne Datei- oder Phasenänderung. Standardwert ist `collect_live=false`. |
| `write_task_report` | Liefert den absoluten Pfad `report` und den lokalen `reportLink`. Ergänze Hinweise über `problems`. |

- Ping-Ziele müssen aus aktuellen Endgeräten, erfolgreich konfigurierten Schnittstellen oder aus `expected.devices[].ip` beziehungsweise `expected.checks[].ping` des genehmigten Plans stammen. Bei teilweisem Paketverlust folgt ein zweiter Versuch. Die letzte Antwort muss gültig sein und null Verlust anzeigen, etwa `0.00%`. Eine reine Statusabfrage reicht für die Prüfung nicht aus.
- `lab_verify(snapshot=true)` speichert auch JSON und SVG. Ergänze `confirm_capture=true` erst nach Zustimmung zum Screenshot. Der Bericht listet die Dateinamen auf. **Screenshots und originale Projektsicherungen enthalten unmaskierte Daten.** Prüfe den Inhalt. Die Textfilterung hat Grenzen. Verwende keine produktiven Zugangsdaten.
- Prüfe nach Konfigurationsänderungen erneut. Nur mit ausdrücklicher Zustimmung darf `accept_incomplete=true` einen als unvollständig markierten Bericht exportieren. Die Aufgabe bleibt offen.

</details>

### Beispiele für Argumente

<details>
<summary>Vollständige Argumente für plan_reference mit zwei Routern</summary>

```json
{
  "topo_path": "two-routers.topo",
  "mermaid": "",
  "task_requirements": "Erstelle in eNSP ein Labor namens two-routers. Verbinde zwei Router vom Typ AR2220, AR1 und AR2, jeweils über GE0/0/0. Weise AR1 die Adresse 10.0.0.1/30 und AR2 die Adresse 10.0.0.2/30 zu. Zeige mir den Entwurf, den Plan und die Annahmen. Öffne die Prüfseite und warte auf meine Freigabe. Erinnere mich vor dem Neuladen von eNSP ans Speichern und frage, ob du das alte Fenster schließen darfst. Prüfe per Ping beide Richtungen zwischen AR1 und AR2. Vergleiche die tatsächliche Topologie mit dem Plan und gib mir einen offline lesbaren HTML-Bericht mit beiden Ergebnissen.",
  "summary": "Verbinde GE0/0/0 an AR1 (10.0.0.1/30) mit GE0/0/0 an AR2 (10.0.0.2/30).",
  "assumptions": [],
  "expected": {
    "devices": [
      {"name": "AR1", "model": "AR2220", "x": 180, "y": 160},
      {"name": "AR2", "model": "AR2220", "x": 600, "y": 160}
    ],
    "links": [
      {"left": "AR1", "leftPort": "GE0/0/0", "right": "AR2", "rightPort": "GE0/0/0"}
    ],
    "checks": [
      {"target": "AR1", "ping": "10.0.0.2"},
      {"target": "AR2", "ping": "10.0.0.1"}
    ]
  },
  "drawing": {
    "title": "Zwei Router · Beispiel",
    "notes": {"AR1": "Zentrale", "AR2": "Filiale"},
    "zones": [{"name": "Transitnetz", "members": ["AR1", "AR2"], "subnet": "10.0.0.0/30"}],
    "linkLabels": [
      {"caption": "Punkt-zu-Punkt", "leftAddress": "10.0.0.1/30", "rightAddress": "10.0.0.2/30"}
    ]
  }
}
```

- Passe die Angaben der Aufgabe an. Verwende bevorzugt `mermaid=""` mit `expected.devices` und `expected.links`. Übernimm die Gerätemittelpunkte `x` und `y` aus der Vorlage oder lasse sie für die automatische Anordnung weg. Bei einfachem Mermaid gib nur den Diagrammtext ohne Codeblockmarkierungen an. Knoten-IDs, Verbindungen und Beschriftungen müssen mit den strukturierten Angaben übereinstimmen.
- `drawing` steuert nur die Beschriftungen. Reihenfolge und Länge von `linkLabels` müssen `expected.links` entsprechen. Verwende `{}` bei Verbindungen ohne Beschriftung. `leftAddress` und `rightAddress` folgen den angegebenen Endpunkten. Konfiguriere die Schnittstellen nach dem Aufbau und gib beide Ping-Richtungen in `checks` an.

</details>

<details>
<summary>Erwartete Topologie und manuelle Prüfung für Router und PC</summary>

```json
{
  "devices": [
    {"name": "R1", "model": "AR2220"},
    {"name": "PC1", "model": "PC", "ip": "192.0.2.2", "mask": 24}
  ],
  "links": [{"left": "R1", "right": "PC1", "leftPort": "GE0/0/0"}],
  "checks": [
    {"target": "R1", "ping": "192.0.2.2", "expect": {"interface": "192.0.2.1/24"}}
  ],
  "manual": ["Bildschirmanzeige des Endgeräts prüfen"]
}
```

Gerätenamen müssen exakt übereinstimmen. Verglichen werden nur angegebene Eigenschaften. Lasse `links` weg, um den Verbindungsvergleich zu überspringen. `links=[]` fordert eine Topologie ohne Verbindungen. Übergib nach der Sichtprüfung `manual_results={"Bildschirmanzeige des Endgeräts prüfen":true}` mit dem tatsächlichen Wahrheitswert an `lab_verify`.

Fehlen sowohl Gerätetests als auch manuelle Prüfungen, bestätige bei reinen Endgerätelaboren die Erreichbarkeit, bei Laboren mit Konsolen die Erfüllung der Anforderungen. Übernimm die Schlüssel aus `manualRequired` unverändert und ohne Übersetzung in `manual_results`. Bei reinen Endgeräten entfällt die Konsolenabfrage und der Start liefert `allReady=false`. Prüfe die Erreichbarkeit manuell.

</details>

## Fehlerbehebung

| Symptom oder Fehler | Vorgehen |
| --- | --- |
| eNSP fehlt oder falsches Laborverzeichnis | Prüfe den Pfad zur `python.exe` der virtuellen Umgebung in `command`, die Datei `eNSP_Client.exe` unter `ENSP_HOME` und die Trennung von Repository und Laboren. Lade MCP neu und rufe `ensp_status` auf. |
| `REVIEW_UNAVAILABLE` / `REVIEW_EXPIRED` | Prüfe den interaktiven Desktop und den Standardbrowser. Die Prüfseite gilt zehn Minuten. Nach Ablauf oder Schließen ohne Freigabe die Vorschau erneut zeigen und eine neue Prüfung anfordern. |
| `PLAN_REQUIRED` / `PLAN_NOT_CONFIRMED` | Prüfe den Pfad. Fehlt der Plan, starte mit `plan_reference`. Andernfalls prüfe Version und Freigabe mit `task_status`. |
| `TASK_EXPIRED` / `TASK_BUSY` | Frage den Status ohne abgelaufene `task_id` ab. Folge nach einem Neustart der Anleitung zur Wiederaufnahme. Bei Belegung warte auf den Abschluss des laufenden Vorgangs. |
| `CONFIRMATION_REQUIRED` / `INVALID_STAGE` | Prüfe `allowedActions` und `requiresUserConfirmation`. Kläre, welche Aktion Zustimmung benötigt, und fahre in der aktuellen Phase fort. |
| `TOPO_ALREADY_EXISTS` / `INVALID_TOPOLOGY` | Prüfe das bestehende Projekt mit `topo_inspect` und behebe die Fehler aus `topo_validate`, ohne es neu anzulegen. |
| `WINDOW_NOT_READY` / `DEVICE_TIMEOUT` | Lass nur ein eNSP-Fenster geöffnet, hebe die Minimierung auf und schließe Dialoge. Prüfe `failures` und den Gerätestatus vor einem neuen Versuch. |
| eNSP-Fehler 40 oder fehlende Switch-Konsole | Prüfe neue Protokolleinträge seit dem Start. `Raw-mode is unavailable` weist auf einen Hyper-V-Konflikt hin. Prüfe bei Switches mögliche Konflikte zwischen WinPcap und Npcap. |
| `CONFIG_FAILED` / `RESULT_UNKNOWN` | Prüfe mit `device_exec`, welche Befehle wirksam wurden. Wiederhole die Befehlsfolge nicht automatisch. |
| `SAVE_FAILED` / `SAVE_UNCONFIRMED` | `applied=true` zusammen mit `saved=false` bedeutet, dass Änderungen gesendet wurden, das Speichern aber unbestätigt ist. Prüfe das Gerät und nutze bei Bedarf `device_save_config`. |
| `VERIFY_FAILED` | Prüfe `results` und `manualRequired`, behebe Fehler, ergänze manuelle Ergebnisse und teste erneut. |
| Beschädigtes Protokoll beim Export | Das Protokoll trennt Aufgaben und Bearbeitungsphasen. Eine abgebrochene letzte Zeile ist behebbar. Ein Fehler mitten in der Datei blockiert den Export. Bewahre das Original auf und vergleiche die angegebene Zeile mit einer Sicherung. |

## Entwicklung

Führe die Tests im Stammverzeichnis des Repositorys aus.

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

Die Tests nutzen automatisch entfernte temporäre Verzeichnisse. Sie prüfen die Wiederaufnahme über stdio-Prozessgrenzen hinweg, Freigaben, Schnittstellennummern, Adresszuordnung im Bericht, Ping-Wiederholungen, seitenweise Konsolenausgabe und Startdiagnose. Geräte, virtuelle Maschinen und Desktopaktionen werden simuliert. Prüfe die Kompatibilität in deiner eNSP-Installation.

## Lizenz und Hinweise

Copyright © 2026 BovidJang. Veröffentlicht unter der [MIT-Lizenz](LICENSE).

ensp-labdesk ist ein unabhängiges Community-Projekt ohne Verbindung zu oder Autorisierung durch Huawei oder das offizielle eNSP-Team. Produktnamen gehören den jeweiligen Rechteinhabern. Beziehe eNSP, VirtualBox und Geräteabbilder separat aus rechtmäßigen Quellen und beachte ihre Lizenzen.
