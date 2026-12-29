# Einrichtung

1. HACS-Ressourcen week-planner-card und card-mod sowie bei Bedarf
   WallPanel, Kiosk Mode und Browser Mod installieren. Das App-Design
   verwendet diese Karten, die App installiert sie nicht selbst.
2. Unter App-Konfiguration die lokalen Kalender als Liste eintragen
   (Name, calendar.Entität, Farbe #RRGGBB). Weitere Entitäten optional.
   Wetter: Temperatur in °C, Wind in km/h, Regenrate in mm/h.
   Stalldienst-Erledigt-Sensor optional; erwartet eine durch Kommata
   getrennte Liste ISO-Daten YYYY-MM-DD. Essenssensor erwartet
   YYYY-MM-DD|Text. Sensoren und Automationen werden nicht angelegt.
   Müllkalender mit sprechenden Ereignisnamen (Papier, Rest, Bio,
   Wertstoff). Browser-ID nur für optionales Browser-Mod-Neuladen.
   Keine Kalender-URLs/Passwörter in öffentliche Issues kopieren.
3. App speichern, neu starten, Ingress-Weboberfläche öffnen,
   Dashboard erstellen/aktualisieren. Auto-Anwendung zunächst aus.
4. HA-Backup und Export des alten GUI-Dashboards anlegen.
   Die App schreibt ausschließlich /config/dashboards/familienkalender.yaml
   und speichert Zustand/Backups in ihrem privaten /data-Verzeichnis.
   Vorhandene abweichende Dateien werden nicht überschrieben.
   Den von der App gezeigten lovelace/dashboards-Eintrag in die bestehende
   configuration.yaml integrieren. Keine doppelten Schlüssel erzeugen;
   HACS-Ressourcenmodus beibehalten. HA-Konfiguration prüfen und HA
   neu starten. Test-Dashboard visuell prüfen. Bei Konflikten alten
   GUI-Dashboard-Pfad behalten und neuen Pfad konfigurieren. Die App
   ändert .storage, secrets.yaml, Backend oder Automationen nicht.
5. Auto-Anwendung im App-Panel erst nach erfolgreichem Test aktivieren.
   Wenn der HA-App-Store eine neue App-Version installiert und startet,
   aktualisiert die App das Design mit unveränderten lokalen Optionen.
   HA-Autoupdate für die App kann, sofern angeboten, separat aktiviert
   werden. Kein separater GitHub-Poller.
6. Rollback deaktiviert die Auto-Anwendung und stellt die vorige
   Dashboard-Datei wieder her. Lokale Änderungen am verwalteten YAML
   blockieren weitere Updates. App-Backups schützen, da sie lokale
   Entitätsnamen und persönliche Einstellungen enthalten können.
7. Optionales Neuladen per Browser Mod wirkt ausschließlich auf die
   konfigurierte Browser-ID. Je nach HA-Version kann der Benutzer
   ein YAML-Dashboard trotzdem explizit aktualisieren müssen.
   Keine App-Updates während eines wichtigen Klingel-Popups.

Keine eingehenden Netzwerkports, kein GitHub-Token. Die App besitzt
Schreibzugriff auf die HA-Konfiguration und lokalen HA-API-Zugriff
für optionalen Browser-Mod-Refresh. Installation nur aus einer
vertrauenswürdigen Quelle. Kein Smart-Home-Schalten durch Alexa.

## Optionale Zusatzfunktionen (ab 1.2.0)

Die Anzeige bleibt unabhängig von der bestehenden Installation. Optional
`rain_today_entity` mit Tagesniederschlag in mm konfigurieren. Die App kann
in ihrer Ingress-Oberfläche ein **separates HA-Paket** herunterladen. Es
enthält ausschließlich lokal konfigurierte Entitäten; es wird nicht
automatisch installiert und schreibt keine bestehende Automation um.

- `camera_entity` (camera.*), `browser_id` und
  `camera_timeout_seconds` (5–180, Standard 30) erzeugen das Script
  `script.fd_eingang_anzeigen`. Browser Mod zeigt den Live-Stream im
  Vollbild, ausschließlich auf dem gewählten Browser, und schließt
  nach Ablauf des Timers. Loxone/Node-RED kann das Script aufrufen,
  wenn die vorhandene funktionierende Klingelautomation später ersetzt
  werden soll. Alternativ `doorbell_entity` (binary_sensor.*) für
  eine HA-Automation. Nicht beide Wege parallel verwenden.
- `night_schedule` aktiviert den Export der zeitgesteuerten Tag-/Nacht-
  Automation (Standardwerte 06:30 und 22:00, lokale HA-Zeit). Dafür
  ist ein `night_mode_entity` vom Typ input_select mit Optionen
  `tag` und `nacht` erforderlich. WallPanel blendet im Nachtprofil
  den schwarzen Bildschirmschoner ein. Keine Personenerkennung.
- `meal_calendars` enthält die gewünschten Mealie-/Essenskalender.
  Der Export erzeugt eine Automation, die die heutigen Termine beim
  HA-Start und alle 15 Minuten in den konfigurierten `meal_entity`
  (input_text, max. 255 Zeichen) schreibt. Bei Ausfall des Kalenders
  wird nicht blind ein leerer Wert gesetzt.
- `export_helpers` ist standardmäßig aus. Falls eingeschaltet,
  enthält das Paket Definitionen für die ausgewählten input_boolean-
  Helfer für Post und Wäsche, input_text für das Essen und input_select
  für den Anzeigemodus. Vorhandene Helfer NICHT doppelt anlegen.
  Sensoren/Aktoren, ICS-Abos und Einkaufslisten werden nicht erzeugt.
- Der Paketexport ist ein Entwurf für eine spätere lokale Installation.
  Vor Einbau HA-Backup machen, Paket auf Konflikte prüfen und nur
  benötigte Abschnitte übernehmen. Alle neuen Automationen enthalten
  `initial_state: false`, damit beim ersten HA-Start nichts ausgelöst
  wird. Nach dem Test diesen Schlüssel bewusst entfernen und die
  Automation aktivieren, damit ihr Zustand über Neustarts erhalten bleibt.
  Bestehende Klingel, Nachtmodus und Essensautomation unverändert lassen,
  solange sie funktionieren.
- Week Planner Card muss für die Datumssymbole mindestens Version 1.9.0
  besitzen; bei Browsern ohne CSS :has() bleiben Sondertermine als
  normale Kalendertermine sichtbar. Echo-Live-Test weiterhin erforderlich.

## V1.3: weitere Anzeigeoptionen

- Geburtstage, Feiertage und Ferien: je einen vorhandenen Kalender wählen.
  Separate Farben und Einträge in Wochen-/Monatsansicht. Die App erzeugt
  keine Feiertagsdaten oder Ferienkalender; vorhandene Entitäten verwenden.
- Terminerinnerungen: `reminder_minutes` (0 = aus, bis 240). Zeigt den
  jeweils nächsten zeitgebundenen Termin der ausgewählten Familienkalender
  im bestehenden unteren Statusbereich. Ganztägige und vergangene Termine
  werden ausgelassen. Kein Push, kein Alexa-Aufruf. Die Aktualität hängt
  von den Kalenderentitäten ab; nicht als sicherheitskritischer Alarm gedacht.
- Optionaler Rückkehr-Export: `return_after_minutes` mindestens 3,
  `browser_activity_entity`, `browser_path_entity`, konkrete Browser-ID
  und Klingelkontakt. Nur für Monat/Einkauf des eigenen Dashboards und bei
  anhaltender Inaktivität ohne Klingelkontakt. Keine dauerhafte Navigation
  oder Bewegungserkennung. Bei nicht vorhandenem Sensor deaktiviert lassen.
- Kompaktere Typografie für schmalere Querformate, sieben Spalten bleiben
  auf Echo-großen Ansichten erhalten. Live-Test am Echo ausstehend.

## V1.4: grafische Einrichtung (empfohlener Weg)

1. Die Ingress-Seite der App öffnen, **Einstellungen auswählen**.
   Die App liest die Entitätsliste über die lokale Supervisor-HA-
   Schnittstelle. Eindeutige Kalender und Statusentitäten werden
   vorgeschlagen. Auswahl prüfen, Namen/Farben ändern und ungenutzte
   Optionen leer lassen. Es werden keine Geräte geschaltet.
2. **Einstellungen speichern**. Kein HA-Neustart. Die Auswahl wird
   ausschließlich in der privaten App-Datenablage gespeichert. Neue
   Einstellungen schalten die Update-Automatik zunächst aus.
3. **Test-Dashboard erstellen / aktualisieren**. Die App erstellt ein
   separates Storage-Dashboard über die Lovelace-WebSocket-Schnittstelle
   (Standardpfad `dashboard-familienkalender-app`). Ein bereits belegter
   Pfad wird grundsätzlich abgelehnt. Keine Änderung der configuration.yaml
   oder direkter Zugriff auf .storage. Dafür muss Home Assistant dem
   Supervisor-App-Token die nötigen Lovelace-Rechte erteilen.
4. Über **Test-Dashboard öffnen** prüfen. Das bisherige Dashboard bleibt
   unverändert. Echo-Adresse erst nach Test umstellen. Die HACS-
   Ressourcen und vorhandenen Klingel-/Nacht-Automationen bleiben
   Voraussetzung; neue optionale Automationen werden weiterhin als
   separates, deaktiviertes Paket angeboten, nicht automatisch installiert.
5. Updates werden nach ausdrücklichem Aktivieren der Automatik bei
   App-Start auf das verwaltete Dashboard angewandt. Die App prüft die ID
   und den Hash des aktuellen Designs vor Änderungen, speichert das vorige
   Design und verifiziert nach dem Schreiben. Kein atomarer serverseitiger
   Compare-and-swap: nicht parallel im HA-Dashboardeditor ändern.
   Eine manuelle Änderung blockiert Updates und Rollback.
6. Bei unbestätigter Erstregistrierung wird nicht automatisch wiederholt
   oder gelöscht. **Fehlversuch zurücksetzen** setzt nur die lokale Sperre
   zurück. Anschließend einen neuen freien Pfad wählen. Falls nötig das
   unvollständige Dashboard später manuell in HA entfernen.
7. Der bisherige YAML-Modus ist weiterhin im aufklappbaren Abschnitt
   verfügbar. Nicht beide Verfahren parallel verwenden.

Die Tests simulieren HA-Aufrufe, Registrierung, Update, Konflikte und
Rollback. Die tatsächliche HA-API-Berechtigung, HACS-Ressourcen,
Browser-Mod-/WallPanel-Kompatibilität und Darstellung sind am Gerät
noch zu prüfen. Keine erweiterten Supervisor-Rechte hinzugefügt.
