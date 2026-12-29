"""Supervisor-managed local app. No GitHub token or outbound downloads."""
import datetime as dt
import hashlib
import html
import json
import os
from pathlib import Path
import re
import secrets
import tempfile
import threading
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import yaml
from renderer import ConfigError, render, route
from support import support_package
from storage import HA, apply_storage, rollback_storage
from wizard import inventory, suggest, markup, parse

ROOT=Path("/data")/"familien_dashboard"
STATE=ROOT/"state.json"
SETTINGS=ROOT/"settings.json"
BACKUP=ROOT/"backups"
TARGET=Path("/homeassistant/dashboards/familienkalender.yaml")
OPTIONS=Path("/data/options.json")
DEFAULTS=yaml.safe_load(Path(__file__).with_name("config.yaml").read_text())
VERSION=DEFAULTS["version"]
CSRF=secrets.token_urlsafe(32)
LOCK=threading.Lock()
OPTS={}

def digest(data): return hashlib.sha256(data).hexdigest()
def now(): return dt.datetime.now(dt.timezone.utc).isoformat()
def atomic(path,data,mode=0o600):
    if path.is_symlink() or path.parent.is_symlink(): raise ConfigError("Symbolischer Link nicht erlaubt")
    fd,temp=tempfile.mkstemp(prefix=".familien-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as out:
            os.fchmod(out.fileno(),mode)
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temp,path)
    finally:
        if os.path.exists(temp): os.unlink(temp)

def save(state): atomic(STATE,json.dumps(state,ensure_ascii=False).encode())
def load():
    if not STATE.exists(): return {"status":"Nicht eingerichtet","installed_version":None,"changed":False}
    return json.loads(STATE.read_text())
def auto_enabled():
    try: return json.loads(SETTINGS.read_text()).get("auto") is True
    except (OSError,ValueError): return False
def auto_set(value): atomic(SETTINGS,json.dumps({"auto":bool(value)}).encode())

def apply(state):
    data=render(OPTS)
    current=state.get("installed_version")
    if TARGET.is_symlink() or TARGET.parent.is_symlink(): raise ConfigError("Symbolischer Link nicht erlaubt")
    if current and not TARGET.is_file(): raise ConfigError("Verwaltete Dashboard-Datei fehlt")
    old=TARGET.read_bytes() if TARGET.is_file() else None
    if current and digest(old)!=state.get("installed_sha256"):
        raise ConfigError("Lokale Dashboard-Änderung – keine Überschreibung")
    if not current and old is not None and old!=data:
        raise ConfigError("Vorhandene Datei abweichend – zuerst manuell sichern und prüfen")
    if old==data:
        state.update(installed_version=VERSION,installed_sha256=digest(data),status="Aktuell",changed=False)
        save(state)
        return
    prev=None
    mode=TARGET.stat().st_mode & 0o777 if old is not None else 0o644
    if old is not None:
        BACKUP.mkdir(mode=0o700,parents=True,exist_ok=True)
        name=digest(old)+".yaml"
        atomic(BACKUP/name,old)
        prev={"version":current,"sha256":digest(old),"file":name}
    TARGET.parent.mkdir(parents=True,exist_ok=True)
    new=dict(state,installed_version=VERSION,installed_sha256=digest(data),previous=prev,
             status="Dashboard aktualisiert" if current else "Datei bereit – YAML-Dashboard einmalig einrichten",
             changed=bool(current))
    atomic(TARGET,data,mode)
    try: save(new)
    except Exception:
        if old is not None: atomic(TARGET,old,mode)
        else: TARGET.unlink(missing_ok=True)
        raise
    state.clear(); state.update(new)

def rollback(state):
    auto_set(False)
    p=state.get("previous")
    if not p or not re.fullmatch(r"[a-f0-9]{64}\.yaml",p.get("file","")):
        raise ConfigError("Keine Sicherung verfügbar")
    if not TARGET.is_file() or TARGET.is_symlink(): raise ConfigError("Dashboard-Datei fehlt")
    old=TARGET.read_bytes()
    backup=BACKUP/p["file"]
    if backup.is_symlink(): raise ConfigError("Ungültige Sicherung")
    data=backup.read_bytes()
    if digest(old)!=state.get("installed_sha256") or digest(data)!=p["sha256"]: raise ConfigError("Datei verändert – Rollback gestoppt")
    mode=TARGET.stat().st_mode & 0o777
    new=dict(state,installed_version=p["version"],installed_sha256=p["sha256"],previous=None,
             status="Vorherige Version wiederhergestellt – Automatik aus",changed=True)
    atomic(TARGET,data,mode)
    try: save(new)
    except Exception:
        atomic(TARGET,old,mode)
        raise
    state.clear(); state.update(new)

def refresh(state,opts=None):
    opts=OPTS if opts is None else opts
    if not opts.get("refresh_echo"): return
    b=opts.get("browser_id") or ""
    if not re.fullmatch(r"[A-Za-z0-9_-]+",b):
        state["refresh_status"]="Browser-ID fehlt oder ungültig"; return
    token=os.environ.get("SUPERVISOR_TOKEN","")
    if not token:
        state["refresh_status"]="HA-API nicht verfügbar"; return
    req=urllib.request.Request("http://supervisor/core/api/services/browser_mod/refresh",
        data=json.dumps({"browser_id":[b]}).encode(),
        headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"},method="POST")
    try:
        with urllib.request.urlopen(req,timeout=8) as response:
            if not 200<=response.status<300: raise RuntimeError()
        state["refresh_status"]="Neuladen angefordert"
    except Exception: state["refresh_status"]="Neuladen fehlgeschlagen – manuell aktualisieren"

def execute(action):
    try:
        state=load()
        state.update(last_check=now(),changed=False)
        try:
            if action=="apply": apply(state)
            elif action=="rollback": rollback(state)
            else: raise ConfigError("Unbekannte Aktion")
            if state.get("changed"): refresh(state)
        except ConfigError as e: state.update(status=str(e),changed=False)
        except Exception: state.update(status="Lokaler Prüf- oder Dateifehler",changed=False)
        save(state)
    finally: LOCK.release()

def local_options():
    path=ROOT/"wizard.json"
    if not path.exists(): return None
    data=json.loads(path.read_text())
    if not isinstance(data,dict): raise ConfigError("Lokale Assistent-Einstellungen ungültig")
    return dict(DEFAULTS["options"],**data)

def storage_state():
    path=ROOT/"storage.json"
    if not path.exists(): return {"status":"Noch nicht eingerichtet","installed_version":None,"changed":False,"auto":False}
    return json.loads(path.read_text())

def storage_save(state):
    atomic(ROOT/"storage.json",json.dumps(state,ensure_ascii=False).encode())

def discovered():
    with HA() as ha: return inventory(ha.call("get_states"))

def setup_page(notice=""):
    try: entities=discovered()
    except ConfigError: entities={}; notice=notice or "Entitäten nicht erreichbar. Erneut öffnen oder Supervisor-Verbindung prüfen."
    opts=local_options()
    if opts is None: opts=suggest(dict(DEFAULTS["options"],**OPTS),entities); opts["refresh_echo"]=False
    return document(markup(opts,entities,CSRF,notice))

def execute_storage(action):
    try:
        s=storage_state()
        opts=local_options()
        s.update(last_check=now(),changed=False)
        try:
            if not opts: raise ConfigError("Zuerst den Einrichtungsassistenten speichern")
            if action=="storage_rollback":
                s["auto"]=False; storage_save(s)
            with HA() as ha:
                if action=="storage_apply":
                    apply_storage(ha,opts,s,storage_save,VERSION)
                    s["dirty"]=False
                elif action=="storage_rollback": rollback_storage(ha,s,storage_save)
                else: raise ConfigError("Unbekannte Aktion")
            if s.get("changed"): refresh(s,opts)
        except ConfigError as exc:
            s.update(status=str(exc),changed=False,auto=False)
        except Exception:
            s.update(status="Registrierung oder Dashboard-Update nicht bestätigt",changed=False,auto=False)
        storage_save(s)
    finally: LOCK.release()

def storage_status():
    try: s=storage_state(); opts=local_options()
    except Exception: return '<section class="panel"><h2>Assistent</h2><p>Lokale Daten nicht lesbar.</p></section>'
    e=lambda v:html.escape(str(v if v is not None else "–"),quote=True)
    busy=LOCK.locked()
    def btn(action,label,disabled=False,cls=""):
        return f'<button name="action" value="{action}" class="{cls}"{" disabled" if disabled or busy else ""}>{label}</button>'
    buttons=btn("storage_apply","Test-Dashboard erstellen / aktualisieren",not opts or s.get("pending"),"primary")
    buttons+=btn("storage_auto_off" if s.get("auto") else "storage_auto_on",
                 "Automatik ausschalten" if s.get("auto") else "Automatik einschalten",not s.get("installed_version") or s.get("dirty") or s.get("pending"))
    buttons+=btn("storage_rollback","Vorheriges Design wiederherstellen",not s.get("previous"))
    if s.get("pending") and not s.get("installed_version"):
        buttons+=btn("storage_abandon","Fehlversuch zurücksetzen")
    link=""
    if s.get("installed_version") and not s.get("pending"):
        slug=route({"dashboard_slug":s["slug"]})
        link=f'<p><a target="_top" href="/{e(slug)}/kalender">Test-Dashboard öffnen</a></p>'
    return f'''<section class="panel"><h2>Einrichtungsassistent</h2>
    <p class="status">{e("Wird verarbeitet …" if busy else s.get("status"))}</p>
    <div class="row"><span>Design-Version</span><strong>{e(s.get("installed_version"))}</strong></div>
    <div class="row"><span>Automatik</span><strong>{e("Ein" if s.get("auto") else "Aus")}</strong></div>
    <p><a class="linkbutton" href="./wizard">Einstellungen auswählen</a></p>{link}
    <form method="post" action="./"><input type="hidden" name="csrf" value="{CSRF}">{buttons}</form>
    <p class="small muted">Bei einem abgebrochenen Erstversuch bleibt ein eventuell erstelltes Dashboard erhalten. Nach Zurücksetzen einen freien Pfad wählen.</p>{"<p>Geänderte Einstellungen sind noch nicht angewendet.</p>" if s.get("dirty") else ""}
    <p class="small muted">Eigenes Dashboard über die lokale HA-Schnittstelle; keine Änderung von configuration.yaml. Automatik erst nach erfolgreichem Test einschalten.</p>
    <p><a href="./support.yaml">Optionale Zusatzautomationen herunterladen</a></p></section>'''

def start(action):
    if not LOCK.acquire(blocking=False): return False
    try: threading.Thread(target=execute_storage if action.startswith('storage_') else execute,args=(action,),daemon=True).start()
    except Exception: LOCK.release(); raise
    return True

def document(body):
    return ('''<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>FamilienDashboard</title><style>
    :root{color-scheme:dark;font:16px system-ui,sans-serif}body{margin:0;background:#111720;color:#e6edf5}main{max-width:760px;margin:auto;padding:20px}a{color:#9edbff}h1{font-size:clamp(25px,6vw,36px)}h2{font-size:19px;margin-top:0}.panel{padding:18px;border:1px solid #354355;border-radius:14px;background:#1b2532;margin:16px 0}.wizard label{display:block;margin:10px 0;font-weight:600}.wizard input:not([type=checkbox]),.wizard select{display:block;width:100%;margin-top:5px;font:inherit;min-height:44px;background:#202e40;color:#e6edf5;border:1px solid #52647a;border-radius:8px;padding:8px;box-sizing:border-box}.pair{display:grid;grid-template-columns:1fr 86px;gap:12px}.calendar{border-bottom:1px solid #354355;padding:8px 0}.check{padding:10px 0}.check input{margin-right:10px}.status{background:#263b48;border-radius:9px;padding:13px;font-weight:600}.primary{background:#1671a0;color:white;border:1px solid #52647a;border-radius:10px;padding:14px;font:inherit;width:100%}p{line-height:1.55}</style></head><body><main>'''+body+"</main></body></html>").encode()

def page():
    try: s=load()
    except Exception: s={"status":"Statusdatei nicht lesbar"}
    e=lambda v:html.escape(str(v if v is not None else "–"))
    status="Wird verarbeitet …" if LOCK.locked() else s.get("status")
    busy=LOCK.locked()
    auto=auto_enabled()
    try: slug=route(OPTS)
    except ConfigError: slug="dashboard-familienkalender"
    snippet=yaml.safe_dump({"lovelace":{"dashboards":{slug:{"mode":"yaml","filename":"dashboards/familienkalender.yaml","title":OPTS.get("title","Familienkalender"),"show_in_sidebar":True}}}},allow_unicode=True,sort_keys=False)
    def button(action,label,disabled=False,cls=""):
        return f'<button name="action" value="{action}" class="{cls}"{" disabled" if disabled or busy else ""}>{label}</button>'
    buttons=button("apply","Dashboard erstellen / aktualisieren",False,"primary")
    buttons+=button("auto_off" if auto else "auto_on","Automatik ausschalten" if auto else "Automatik einschalten",not s.get("installed_version"))
    buttons+=button("rollback","Vorherige Version wiederherstellen",not s.get("previous"))
    rows=[]
    for label,val in [("App-Version",VERSION),("Installiertes Design",s.get("installed_version")),
                      ("Vorherige Version",(s.get("previous") or {}).get("version")),
                      ("Letzte Prüfung (UTC)",s.get("last_check")),
                      ("Automatik bei App-Start","Ein" if auto else "Aus"),
                      ("Echo-Aktualisierung",s.get("refresh_status"))]:
        rows.append(f"<div class='row'><span>{label}</span><strong>{e(val)}</strong></div>")
    return f"""<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>FamilienDashboard</title><style>
    :root{{color-scheme:light dark;font:16px system-ui,sans-serif}}body{{margin:0;background:#111720;color:#e6edf5}}main{{max-width:760px;margin:auto;padding:22px}}h1{{font-size:clamp(25px,6vw,36px);margin:0}}h2{{font-size:18px;margin:0 0 15px}}p{{line-height:1.55}}.muted{{color:#a7b3c3}}.panel{{background:#1b2532;border:1px solid #354355;border-radius:16px;padding:20px;margin-top:18px}}.row{{display:flex;justify-content:space-between;gap:12px;padding:12px 0;border-bottom:1px solid #354355}}.row strong{{text-align:right;overflow-wrap:anywhere}}.status{{background:#263b48;border-radius:9px;padding:13px;font-weight:600;overflow-wrap:anywhere}}form{{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:10px;margin-top:20px}}button{{min-height:48px;border:1px solid #52647a;background:#263444;color:white;border-radius:10px;padding:9px;font:inherit;cursor:pointer}}button:disabled{{opacity:.45;cursor:default}}.primary{{background:#1671a0}}a{{color:#9edbff}}.linkbutton{{display:inline-block;background:#1671a0;color:#fff;padding:12px;border-radius:9px;text-decoration:none}}code,pre{{white-space:pre-wrap;overflow-wrap:anywhere}}.small{{font-size:13px}}</style></head>
    <body><main><h1>FamilienDashboard</h1><p class="muted">bohl.it · ohne GitHub-Token · V{e(VERSION)}</p>{storage_status()}<details><summary>Manuelle YAML-Installation (bisheriger Modus)</summary><section class="panel"><h2>Dashboard-Status</h2><p class="status">{e(status)}</p>{''.join(rows)}
    <form method="post" action="./"><input type="hidden" name="csrf" value="{CSRF}">{buttons}</form><p class="small muted">Für aktuellen Status Seite neu laden. Rollback deaktiviert die Automatik.</p></section>
    <section class="panel"><h2>Einmalige Einrichtung</h2><p>Kalender und weitere Entitäten in der HA-App-Konfiguration hinterlegen, speichern und App neu starten. Dann Dashboard erstellen. Vorhandene abweichende Dateien werden nicht überschrieben.</p>
    <p>Backup anlegen und folgende Einstellungen zur vorhandenen <code>configuration.yaml</code> ergänzen (keine doppelten Schlüssel):</p><pre>{e(snippet)}</pre>
    <p>Optional: <a style="color:#9edbff" href="./support.yaml">Zusatzfunktionen als HA-Paket herunterladen</a> (Eingangskamera/Klingel, Zeitsteuerung und Essenskalender; nur wenn konfiguriert). Keine automatische Installation, vorhandene Automationen behalten.</p><p>HA-Konfiguration prüfen und neu starten. Bei vorhandener GUI-Version zuerst einen anderen Dashboard-Pfad wählen und testen. Bestehende Automationen, Helfer und Ressourcen bleiben unverändert.</p><p>Die HA-App aktualisiert das Design beim Start, wenn Automatik eingeschaltet ist. App-Updates kommen aus dem Home-Assistant-App-Store. Nach einem Rollback die Automatik erst bei einer geprüften neuen Version wieder einschalten.</p></section></details></main></body></html>""".encode()

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*_): pass
    def allowed(self):
        if self.client_address[0]!="172.30.32.2": self.send_error(403); return False
        return True
    def do_GET(self):
        if not self.allowed(): return
        path=urllib.parse.urlsplit(self.path).path
        if path == "/support.yaml":
            try: data=support_package(local_options() or OPTS)
            except ConfigError as exc:
                self.send_error(400, str(exc).encode("ascii","replace").decode()); return
            self.send_response(200)
            for k,v in {"Content-Type":"application/yaml; charset=utf-8",
                        "Content-Disposition":'attachment; filename="familien_dashboard_support.yaml"',
                        "Cache-Control":"no-store", "X-Content-Type-Options":"nosniff",
                        "Content-Length":str(len(data))}.items(): self.send_header(k,v)
            self.end_headers(); self.wfile.write(data); return
        if path not in ("/","","/wizard"): self.send_error(404); return
        data=setup_page() if path=="/wizard" else page()
        self.send_response(200)
        for k,v in {"Content-Type":"text/html; charset=utf-8","Cache-Control":"no-store","Content-Security-Policy":"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'","X-Content-Type-Options":"nosniff","Content-Length":str(len(data))}.items(): self.send_header(k,v)
        self.end_headers(); self.wfile.write(data)
    def do_POST(self):
        if not self.allowed(): return
        path=urllib.parse.urlsplit(self.path).path
        if path not in ("/","","/wizard"): self.send_error(404); return
        try:
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=65536: raise ValueError()
            form=urllib.parse.parse_qs(self.rfile.read(n).decode())
            if not secrets.compare_digest(form.get("csrf",[""])[0],CSRF): self.send_error(403); return
            if path=="/wizard":
                if not LOCK.acquire(blocking=False): self.send_error(409,"App beschaeftigt"); return
                try:
                    opts=local_options() or dict(DEFAULTS["options"],**OPTS)
                    try: entities=discovered()
                    except ConfigError: entities={}
                    state=storage_state()
                    if state.get("installed_version"): opts["storage_registered"]=True
                    options=parse(form,opts,entities)
                    options.pop("storage_registered",None)
                    if state.get("pending"): raise ConfigError("Registrierung zuerst manuell prüfen")
                    # Disable auto BEFORE saving new settings (fail closed on interruption).
                    state.update(auto=False,dirty=True)
                    storage_save(state)
                    atomic(ROOT/"wizard.json",json.dumps(options,ensure_ascii=False).encode())
                except ConfigError as exc:
                    data=setup_page(str(exc))
                    self.send_response(400)
                    for k,v in {"Content-Type":"text/html; charset=utf-8","Cache-Control":"no-store","Content-Security-Policy":"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'","X-Content-Type-Options":"nosniff","Content-Length":str(len(data))}.items(): self.send_header(k,v)
                    self.end_headers(); self.wfile.write(data); return
                finally: LOCK.release()
                self.send_response(303); self.send_header("Location","./"); self.send_header("Cache-Control","no-store"); self.end_headers(); return
            action=form.get("action",[""])[0]
            if action in ("apply","rollback","storage_apply","storage_rollback"): start(action)
            elif action in ("storage_auto_on","storage_auto_off"):
                if LOCK.acquire(blocking=False):
                    try:
                        s=storage_state()
                        s["auto"]=action=="storage_auto_on" and bool(s.get("installed_version")) and not s.get("pending") and not s.get("dirty")
                        if s["auto"]: auto_set(False)
                        storage_save(s)
                    finally: LOCK.release()
            elif action=="storage_abandon":
                if LOCK.acquire(blocking=False):
                    try:
                        s=storage_state()
                        if s.get("pending") and not s.get("installed_version"):
                            storage_save({"status":"Fehlversuch zurückgesetzt – neuen freien Pfad wählen","auto":False,"dirty":True})
                    finally: LOCK.release()
            elif action in ("auto_on","auto_off"):
                if LOCK.acquire(blocking=False):
                    try: auto_set(action=="auto_on" and bool(load().get("installed_version")) and not storage_state().get("installed_version"))
                    finally: LOCK.release()
            else: self.send_error(400); return
        except Exception: self.send_error(400); return
        self.send_response(303); self.send_header("Location","./"); self.send_header("Cache-Control","no-store"); self.end_headers()

def main():
    os.umask(0o077)
    ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
    OPTS.update(json.loads(OPTIONS.read_text()))
    s=storage_state()
    if s.get("auto") and s.get("installed_version") and not s.get("dirty"): start("storage_apply")
    elif not s.get("installed_version") and not s.get("pending") and auto_enabled() and load().get("installed_version"): start("apply")
    print("FamilienDashboard gestartet – Ingress")
    ThreadingHTTPServer(("0.0.0.0",8099),Handler).serve_forever()

if __name__=="__main__": main()
