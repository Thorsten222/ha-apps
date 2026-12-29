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
