# bohl.it Home Assistant Apps

## FamilienDashboard

Familienkalender für Home Assistant OS. Einrichtungsdaten bleiben lokal.
Kein GitHub-PAT erforderlich. App Store → Repositories: die URL dieses
öffentlichen Repositorys hinzufügen und die FamilienDashboard-App installieren.

Die App nutzt ein generisches Lovelace-Design, das aus den lokalen
App-Optionen eine YAML-Datei erzeugt. HA-Integrationen und Kalender müssen
bereits eingerichtet sein. Das Dashboard wird einmalig in configuration.yaml
registriert; die App rührt bestehende Konfigurationen nicht an.
App-Updates kommen über den HA-App-Store, automatische Design-Anwendung
beim App-Start ist nach erfolgreichem Test optional aktivierbar.
Siehe DOCS.md in der App.

Ab Version 1.4 ist der grafische Einrichtungsassistent der empfohlene
Weg: vorhandene Entitäten auswählen, ein separates Test-Dashboard
registrieren und nach dem Test optional automatische Updates aktivieren.
Die Registrierung nutzt die lokale HA-WebSocket-API; kein GitHub-PAT
oder manuelles Bearbeiten der HA-Konfiguration für das Test-Dashboard.
Die bisherige YAML-Methode bleibt verfügbar.
