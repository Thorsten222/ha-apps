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
