"""HA storage dashboards via the local Supervisor WebSocket; never edit .storage."""
import hashlib
import json
import os
import yaml
from renderer import ConfigError, render, route

class HA:
    def __init__(self):
        self.socket = None
        self.counter = 0

    def __enter__(self):
        token = os.environ.get("SUPERVISOR_TOKEN")
        if not token:
            raise ConfigError("Lokale HA-Schnittstelle nicht verfügbar")
        try:
            import websocket
            self.socket = websocket.create_connection(
                "ws://supervisor/core/websocket", timeout=12, suppress_origin=True,
                http_no_proxy=["supervisor"], redirect_limit=0)
            if self.receive().get("type") != "auth_required":
                raise ValueError()
            self.socket.send(json.dumps({"type":"auth","access_token":token}))
            if self.receive().get("type") != "auth_ok":
                raise ValueError()
            return self
        except Exception:
            self.__exit__(None,None,None)
            raise ConfigError("HA-Schnittstelle nicht erreichbar oder Berechtigung fehlt") from None

    def __exit__(self,*_):
        if self.socket:
            try: self.socket.close(timeout=1)
            except Exception: pass

    def receive(self):
        return json.loads(self.socket.recv())

    def call(self, kind, **data):
        try:
            self.counter += 1
            self.socket.send(json.dumps(dict(data,id=self.counter,type=kind)))
            for _ in range(30):
                response = self.receive()
                if response.get("id") != self.counter: continue
                if response.get("type") != "result" or not response.get("success"):
                    break
                return response.get("result")
        except Exception:
            pass
        raise ConfigError("HA-Anfrage fehlgeschlagen: "+kind) from None

def hash_config(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()

def dashboard(ha, slug):
    rows = ha.call("lovelace/dashboards/list")
    if not isinstance(rows,list): raise ConfigError("Dashboard-Liste nicht verfügbar")
    matches=[r for r in rows if isinstance(r,dict) and r.get("url_path")==slug]
    if len(matches)>1: raise ConfigError("Dashboard-Pfad mehrdeutig")
    return matches[0] if matches else None

def current_config(ha,slug):
    config=ha.call("lovelace/config",url_path=slug)
    if not isinstance(config,dict): raise ConfigError("Dashboard-Konfiguration nicht lesbar")
    return config

def put(ha,slug,config):
    ha.call("lovelace/config/save",url_path=slug,config=config)
    if hash_config(current_config(ha,slug))!=hash_config(config):
        raise ConfigError("HA konnte gespeichertes Dashboard nicht exakt bestätigen")

def owned(ha,state,slug):
    row=dashboard(ha,slug)
    if not row or row.get("mode")!="storage" or row.get("id")!=state.get("dashboard_id"):
        raise ConfigError("Verwaltetes Dashboard fehlt oder wurde ersetzt")
    actual=current_config(ha,slug)
    if hash_config(actual)!=state.get("installed_sha256"):
        raise ConfigError("Dashboard wurde lokal geändert – keine Überschreibung")
    return actual

def apply_storage(ha, opts, state, write, version):
    slug=route(opts)
    data=yaml.safe_load(render(opts))
    if state.get("pending"):
        raise ConfigError("Vorherige Registrierung unvollständig – vorhandenes Dashboard zuerst manuell prüfen")
    if state.get("installed_version"):
        if slug!=state.get("slug"):
            raise ConfigError("Dashboard-Pfad nach Einrichtung nicht änderbar")
        old=owned(ha,state,slug)
        if hash_config(old)==hash_config(data):
            state.update(installed_version=version,status="Aktuell",changed=False)
            write(state); return
        previous={"version":state["installed_version"],"sha256":hash_config(old),"config":old}
        # Persist backup before remote write, also on interrupted updates.
        state["previous"]=previous
        write(state)
        put(ha,slug,data)
        state.update(installed_version=version,installed_sha256=hash_config(data),
                     status="Dashboard aktualisiert",changed=True)
        write(state); return

    if dashboard(ha,slug):
        raise ConfigError("Dashboard-Pfad bereits vergeben – bitte anderen Testpfad wählen")
    # Record intent before creation so a dropped response never triggers an overwrite.
    state.update(pending=True,slug=slug,status="Registrierung läuft")
    write(state)
    row=ha.call("lovelace/dashboards/create",url_path=slug,title=data["title"],
                icon="mdi:calendar-month",mode="storage",show_in_sidebar=True,require_admin=False)
    if not isinstance(row,dict) or not isinstance(row.get("id"),str):
        raise ConfigError("Registrierung nicht bestätigt")
    state["dashboard_id"]=row["id"]
    write(state)
    verified=dashboard(ha,slug)
    if not verified or verified.get("id")!=row["id"] or verified.get("mode")!="storage":
        raise ConfigError("Registrierung nicht eindeutig bestätigt")
    put(ha,slug,data)
    state.update(pending=False,installed_version=version,installed_sha256=hash_config(data),
                 status="Test-Dashboard bereit",changed=False,previous=None)
    write(state)

def rollback_storage(ha,state,write):
    if state.get("pending") or not state.get("installed_version"):
        raise ConfigError("Kein vollständig registriertes Dashboard")
    old=state.get("previous")
    if not old or hash_config(old.get("config"))!=old.get("sha256"):
        raise ConfigError("Keine gültige Sicherung verfügbar")
    slug=state["slug"]
    owned(ha,state,slug)
    put(ha,slug,old["config"])
    state.update(installed_version=old["version"],installed_sha256=old["sha256"],
                 previous=None,status="Vorheriges Design wiederhergestellt – Automatik aus",changed=True)
    write(state)
