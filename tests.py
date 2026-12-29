import copy
from pathlib import Path
import tempfile
import sys
import yaml
root=Path(__file__).parent
sys.path.insert(0,str(root/"familien_dashboard"))
import app
from renderer import render,ConfigError
opts={"title":"Test-Familienkalender","dashboard_slug":"dashboard-test",
      "calendars":[{"name":"Person A","entity":"calendar.person_a","color":"#a47ae2"},{"name":"Person B","entity":"calendar.person_b","color":"#fad165"}],
      "waste_calendar":"calendar.waste_test","stable_calendar":"calendar.stable_test",
      "stable_completed_entity":"sensor.finished_dates",
      "temperature_entity":"sensor.outside","wind_entity":"sensor.wind",
      "rain_entity":"sensor.rain","mail_entity":"binary_sensor.mail",
      "laundry_entity":"input_boolean.wash","meal_entity":"input_text.food",
      "shopping_entity":"todo.shopping_test","wallpanel_user":"wall_test",
      "display_name":"Wall Test","night_mode_entity":"input_select.display_mode",
      "keep_silk_open":False}
d=yaml.safe_load(render(opts))
cards=d["views"][0]["cards"][0]["cards"]
week=next(x for x in cards if x["type"]=="custom:week-planner-card")
assert [x["entity"] for x in week["calendars"]]==["calendar.person_a","calendar.person_b","calendar.waste_test","calendar.stable_test"]
assert 'calendar.waste_test' in week["card_mod"]["style"]
assert 'sensor.finished_dates' in week["card_mod"]["style"]
assert 'sensor.outside' in cards[0]["cards"][2]["content"]
assert "user.wall_test" in d["wallpanel"]["profiles"]
assert d["wallpanel"]["profile_entity"]=="input_select.display_mode"
assert d["kiosk_mode"]["user_settings"][0]["users"]==["Wall Test"]
assert d["views"][2]["cards"][0]["cards"][1]["entity"]=="todo.shopping_test"
assert d["views"][2]["cards"][0]["cards"][0]["tap_action"]["navigation_path"]=="/dashboard-test/kalender"
assert not any(c.get("type")=="iframe" for c in cards)
minimal={"calendars":[opts["calendars"][0]]}
m=yaml.safe_load(render(minimal))
assert "wallpanel" not in m and "kiosk_mode" not in m
assert len(m["views"])==2
for invalid in ({"calendars":[]},{"calendars":[{"name":"X","entity":"calendar.x'","color":"#000000"}]}):
    try: render(invalid)
    except ConfigError: pass
    else: raise AssertionError("Ungültige Eingabe akzeptiert")
with tempfile.TemporaryDirectory() as temp:
    p=Path(temp)
    app.ROOT=p/"data"; app.ROOT.mkdir()
    app.STATE=app.ROOT/"state.json"; app.SETTINGS=app.ROOT/"settings.json"
    app.BACKUP=app.ROOT/"backups"; app.TARGET=p/"config/dashboards/familienkalender.yaml"
    app.OPTS.update(opts)
    app.TARGET.parent.mkdir(parents=True)
    app.TARGET.write_text("existing different")
    try: app.apply(app.load())
    except ConfigError: pass
    else: raise AssertionError("Bestehende Datei überschrieben")
    assert app.TARGET.read_text()=="existing different"
    app.TARGET.unlink()
    state=app.load(); app.apply(state)
    initial=app.TARGET.read_bytes()
    assert state["installed_version"]==app.VERSION
    assert not app.auto_enabled()
    app.OPTS["title"]="Test Update"
    app.apply(state)
    assert app.TARGET.read_bytes()!=initial
    assert state["previous"]
    app.auto_set(True)
    app.rollback(state)
    assert app.TARGET.read_bytes()==initial
    assert not app.auto_enabled()
    app.TARGET.write_text("local edit")
    try: app.apply(state)
    except ConfigError: pass
    else: raise AssertionError("Lokale Änderung überschrieben")
    assert app.TARGET.read_text()=="local edit"
    assert b"ohne GitHub-Token" in app.page()
cfg=yaml.safe_load((root/"familien_dashboard/config.yaml").read_text())
assert cfg["ingress"] and cfg["panel_admin"] and not cfg.get("ports")
assert "github_token" not in cfg["options"]
print("Konfiguration, Kalender, optionale Funktionen, lokale Daten, Konfliktschutz, Update, Rollback und Ingress: OK")

# Optional local support package: no live service calls and no file writes.
from support import support_package
from jinja2 import Environment
extra=dict(opts, camera_entity="camera.front", doorbell_entity="binary_sensor.doorbell",
           browser_id="test_browser", camera_timeout_seconds=45, night_schedule=True,
           day_start="06:30", night_start="22:00", meal_calendars=["calendar.lunch"],
           meal_entity="input_text.food", export_helpers=True, rain_today_entity="sensor.rain_today")
pkg=yaml.safe_load(support_package(extra))
popup=pkg["script"]["fd_eingang_anzeigen"]["sequence"][0]["data"]
assert popup["browser_id"]==["test_browser"]
assert popup["initial_style"]=="fullscreen" and popup["timeout"]==45000
assert popup["content"]["entity"]=="camera.front" and popup["content"]["camera_view"]=="live"
assert all(a["initial_state"] is False for a in pkg["automation"])
assert pkg["automation"][0]["triggers"][0]["to"]=="on"
assert pkg["input_select"]["display_mode"]["options"]==["tag","nacht"]
assert pkg["input_text"]["food"]["max"]==255
assert "fd_eingang_anzeigen" in pkg["script"]
from renderer import strings
for v in strings(pkg):
    if "{{" in v or "{%" in v: Environment().parse(v)
import datetime as dt
profile=pkg["automation"][1]["actions"][0]["data"]["option"]
for hour,minute,expected in [(5,0,"nacht"),(6,30,"tag"),(21,59,"tag"),(22,0,"nacht")]:
    assert Environment().from_string(profile).render(now=lambda:dt.datetime(2026,1,1,hour,minute))==expected
meal=pkg["automation"][2]["actions"][1]["data"]["value"]
assert Environment().from_string(meal).render(now=lambda:dt.datetime(2026,1,1),meals={"calendar.lunch":{"events":[{"summary":"Pasta"},{"summary":"Pasta"}]}})=="2026-01-01|Pasta"
assert "sensor.rain_today" in yaml.safe_load(render(extra))["views"][0]["cards"][0]["cards"][0]["cards"][2]["content"]
for invalid in (dict(extra,browser_id=""),dict(extra,camera_timeout_seconds=1),dict(extra,day_start="22:00"),dict(extra,meal_calendars=["sensor.x"]),dict(extra,night_mode_entity="sensor.mode")):
    try: support_package(invalid)
    except ConfigError: pass
    else: raise AssertionError("Ungültiges Zusatzpaket akzeptiert")
assert "automation" not in yaml.safe_load(support_package(dict(extra,doorbell_entity="",night_schedule=False,meal_calendars=[])))
assert "input_select" not in yaml.safe_load(support_package(dict(extra,export_helpers=False)))
assert cfg["options"]["export_helpers"] is False
print("Kamera, gezieltes Popup, Klingeltrigger, Uhrzeiten, Essensdaten, lokale Helfer und Export: OK")

# V1.3: optional category calendars, timely reminders, safe return only to this dashboard.
from storage import apply_storage, rollback_storage, hash_config
from wizard import inventory, suggest, markup, parse, FIELDS, TEXT, NUM, BOOL
expanded=dict(extra,birthday_calendar="calendar.birthdays",holiday_calendar="calendar.holidays",
              vacation_calendar="calendar.school_break",reminder_minutes=60,return_after_minutes=5,
              browser_activity_entity="binary_sensor.display_activity",browser_path_entity="sensor.display_path")
d=yaml.safe_load(render(expanded))
cards=d["views"][0]["cards"][0]["cards"]
week=next(x for x in cards if x["type"]=="custom:week-planner-card")
assert {"calendar.birthdays","calendar.holidays","calendar.school_break"} <= {x["entity"] for x in week["calendars"]}
assert {"calendar.birthdays","calendar.holidays","calendar.school_break"} <= set(d["views"][1]["cards"][0]["entities"])
footer=next(c for c in cards[1:] if c["type"]=="markdown")["content"]
assert "3600" in footer and "calendar.person_a" in footer
pkg=yaml.safe_load(support_package(expanded))
ret=next(a for a in pkg["automation"] if a["id"]=="fd_kalender_rueckkehr")
assert not ret["initial_state"] and ret["actions"][0]["data"]["path"]=="/dashboard-test/kalender"
assert "dashboard-test/einkauf" in ret["conditions"][2]["value_template"]
try: support_package(dict(expanded,doorbell_entity=""))
except ConfigError: pass
else: raise AssertionError("Ungesicherte Rückkehr")
# Exercise whole reminder template with simulated HA functions, including all-day skip.
fixed=dt.datetime(2026,1,1,12,tzinfo=dt.timezone.utc)
attrs={"calendar.person_a":{"start_time":fixed+dt.timedelta(minutes=24,seconds=1),"message":"Training","all_day":False},
       "calendar.person_b":{"start_time":fixed+dt.timedelta(minutes=30),"message":"Ganztägig","all_day":True}}
def ts(v,default=None): return v.timestamp() if isinstance(v,dt.datetime) else default
rem=Environment().from_string(footer).render(now=lambda:fixed,as_timestamp=ts,
    state_attr=lambda eid,k:attrs.get(eid,{}).get(k),
    states=lambda eid:"unknown",is_state=lambda *args:False,has_value=lambda *args:False)
assert "Training · 25 Min." in rem and "Ganztägig" not in rem, rem

# V1.4: mocked HA WebSocket service contract, no real HA traffic or writes.
class FakeHA:
    def __init__(self):
        self.rows={}
        self.configs={}
        self.calls=[]
        self.fail_save=False
    def call(self,kind,**data):
        self.calls.append((kind,copy.deepcopy(data)))
        slug=data.get("url_path")
        if kind=="lovelace/dashboards/list": return list(self.rows.values())
        if kind=="lovelace/dashboards/create":
            assert slug not in self.rows
            row={"id":"created-"+slug,"url_path":slug,"mode":"storage"}
            self.rows[slug]=row; return row
        if kind=="lovelace/config/save":
            if self.fail_save: raise ConfigError("Simulierter HA-Fehler")
            assert self.rows[slug]["mode"]=="storage"
            self.configs[slug]=copy.deepcopy(data["config"]); return None
        if kind=="lovelace/config": return copy.deepcopy(self.configs[slug])
        raise AssertionError(kind)
fake=FakeHA(); state={}; history=[]
writer=lambda s:history.append(copy.deepcopy(s))
fake.rows["dashboard-old"]={"id":"existing","url_path":"dashboard-old","mode":"storage"}
fake.configs["dashboard-old"]={"title":"Alt"}
apply_storage(fake,expanded,state,writer,"1.4.0")
assert state["installed_version"]=="1.4.0" and not state["pending"]
assert fake.configs["dashboard-old"]=={"title":"Alt"}
first=copy.deepcopy(fake.configs["dashboard-test"])
apply_storage(fake,dict(expanded,title="Neu"),state,writer,"1.4.1")
assert state["previous"]["config"]==first
rollback_storage(fake,state,writer)
assert fake.configs["dashboard-test"]==first and state["installed_version"]=="1.4.0"
fake.configs["dashboard-test"]["title"]="Manuell"
try: apply_storage(fake,expanded,state,writer,"1.4.1")
except ConfigError: pass
else: raise AssertionError("Lokale Änderung überschrieben")
try: apply_storage(fake,dict(expanded,dashboard_slug="dashboard-old"),{},writer,"1.4.0")
except ConfigError: pass
else: raise AssertionError("Fremdes Dashboard überschrieben")
broken=FakeHA(); broken.fail_save=True; pending={}
try: apply_storage(broken,expanded,pending,writer,"1.4.0")
except ConfigError: pass
else: raise AssertionError("Fehler nicht erkannt")
assert pending["pending"]
before=len(broken.calls)
try: apply_storage(broken,expanded,pending,writer,"1.4.0")
except ConfigError: pass
else: raise AssertionError("Unklare Registrierung wiederholt")
assert len(broken.calls)==before

# Discovery and wizard submission are read-only until explicit registration.
entities=inventory([{"entity_id":"calendar.family","attributes":{"friendly_name":"Familie"}},
                    {"entity_id":"calendar.trash","attributes":{"friendly_name":"Müllabfuhr"}},
                    {"entity_id":"sensor.outside","attributes":{"friendly_name":"Außentemperatur"}},
                    {"entity_id":"camera.front","attributes":{"friendly_name":"Eingang"}},
                    {"entity_id":"switch.private","attributes":{"friendly_name":"Nicht benötigt"}}])
base=dict(cfg["options"])
proposal=suggest(base,entities)
assert proposal["calendars"][0]["entity"]=="calendar.family"
assert proposal["waste_calendar"]=="calendar.trash" and proposal["temperature_entity"]=="sensor.outside"
assert not proposal["camera_entity"] and "switch.private" not in entities
form={}
for k,_ in TEXT: form[k]=[str(proposal[k])]
for k,_,_,_ in NUM: form[k]=[str(proposal[k])]
for k,_ in BOOL:
    if proposal.get(k): form[k]=["on"]
for k,_,_ in FIELDS: form[k]=[proposal.get(k,"")]
form.update(cal_0=["calendar.family"],name_0=["Familie"],color_0=["#a47ae2"])
configured=parse(form,proposal,entities)
assert configured["dashboard_slug"]=="dashboard-familienkalender-app"
assert configured["calendars"][0]["entity"]=="calendar.family"
assert "calendar.family" in markup(configured,entities,"csrf-token")
assert "&lt;script&gt;" in markup(configured,{"calendar.family":"<script>"},"csrf-token")
form["cal_0"]=["invalid"]
try: parse(form,proposal,entities)
except ConfigError: pass
else: raise AssertionError("Ungültiges Wizard-Formular akzeptiert")
print("Zusatzkalender, Erinnerungen, sichere Rückkehr, Entitätserkennung, Assistent, Storage-Registrierung, Konfliktschutz und Rollback: OK")

# Exercise actual Ingress handlers with a simulated trusted proxy and fake HA.
import threading, urllib.request, urllib.parse, urllib.error
from http.server import ThreadingHTTPServer
with tempfile.TemporaryDirectory() as temp:
    app.ROOT=Path(temp)
    app.STATE=app.ROOT/"state.json"; app.SETTINGS=app.ROOT/"settings.json"
    app.OPTS.clear(); app.OPTS.update(base)
    app.discovered=lambda: entities
    class TestIngress(app.Handler):
        def allowed(self): return True
    server=ThreadingHTTPServer(("127.0.0.1",0),TestIngress)
    worker=threading.Thread(target=server.serve_forever,daemon=True); worker.start()
    url="http://127.0.0.1:"+str(server.server_port)
    try:
        assert b"Einrichtungsassistent" in urllib.request.urlopen(url+"/wizard").read()
        form["cal_0"]=["calendar.family"]
        form["csrf"]=[app.CSRF]
        form["title"]=["Test"]
        data=urllib.parse.urlencode(form,doseq=True).encode()
        with urllib.request.urlopen(urllib.request.Request(url+"/wizard",data=data)) as response:
            assert response.status==200 and b"Test-Dashboard erstellen" in response.read()
        assert app.local_options()["calendars"][0]["entity"]=="calendar.family"
        assert app.storage_state()["dirty"] and not app.storage_state()["auto"]
        assert not app.STATE.exists()
        try: urllib.request.urlopen(urllib.request.Request(url+"/wizard",data=b"csrf=invalid"))
        except urllib.error.HTTPError as ex: assert ex.code==403
        else: raise AssertionError("Ungültiges CSRF akzeptiert")
    finally:
        server.shutdown(); server.server_close(); worker.join()
print("Ingress-Assistent, lokale Speicherung und CSRF-Schutz: OK")
