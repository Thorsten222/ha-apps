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
