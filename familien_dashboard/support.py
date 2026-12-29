"""Generate optional local HA support YAML. Never install or execute it."""
import re
import yaml
from renderer import ConfigError, optional_entity, route

def support_package(opts):
    result = {}
    automations = []
    camera = optional_entity(opts, "camera_entity", {"camera"})
    doorbell = optional_entity(opts, "doorbell_entity", {"binary_sensor"})
    browser = opts.get("browser_id") or ""
    if camera:
        if not isinstance(browser, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", browser):
            raise ConfigError("Für die Eingangskamera eine konkrete Browser-ID hinterlegen")
        seconds = opts.get("camera_timeout_seconds", 30)
        if type(seconds) is not int or not 5 <= seconds <= 180:
            raise ConfigError("Kamera-Anzeigedauer: 5–180 Sekunden")
        result["script"] = {
            "fd_eingang_anzeigen": {
                "alias": "FamilienDashboard – Eingang anzeigen",
                "mode": "restart",
                "sequence": [{
                    "action": "browser_mod.popup",
                    "data": {
                        "browser_id": [browser], "title": "Eingang",
                        "initial_style": "fullscreen", "adaptive": False,
                        "timeout": seconds * 1000, "timeout_hide_progress": True,
                        "tag": "fd_eingang",
                        "content": {
                            "type": "picture-entity", "entity": camera,
                            "camera_view": "live", "show_name": False,
                            "show_state": False, "fit_mode": "contain",
                            "card_mod": {"style": "ha-card { border: 0; box-shadow: none; background: black; }"},
                        },
                    },
                }],
            },
        }
        if doorbell:
            automations.append({
                "id": "fd_eingang_klingel", "alias": "FamilienDashboard – Klingel",
                "initial_state": False, "mode": "restart",
                "triggers": [{"trigger": "state", "entity_id": doorbell, "from": "off", "to": "on"}],
                "actions": [{"action": "script.fd_eingang_anzeigen"}],
            })
    elif doorbell:
        raise ConfigError("Für den Klingelkontakt fehlt eine Kamera")
    night = optional_entity(opts, "night_mode_entity", {"input_select", "sensor"})
    if opts.get("night_schedule", False):
        if not night.startswith("input_select."):
            raise ConfigError("Zeitsteuerung benötigt einen input_select mit tag und nacht")
        day, evening = (opts.get(k, default) for k, default in
                        [("day_start", "06:30"), ("night_start", "22:00")])
        for t in (day, evening):
            if not isinstance(t, str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", t):
                raise ConfigError("Tag-/Nachtzeit im Format HH:MM eingeben")
        if day == evening:
            raise ConfigError("Tag- und Nachtzeit müssen unterschiedlich sein")
        # Also restores the correct profile after a HA restart; works over midnight.
        profile = ("{% set t = now().strftime('%H:%M') %}"
                   "{% set day = '" + day + "' %}{% set night = '" + evening + "' %}"
                   "{{ 'tag' if (day <= t < night if day < night else t >= day or t < night) else 'nacht' }}")
        automations.append({
            "id": "fd_anzeige_tag_nacht", "alias": "FamilienDashboard – Tag/Nacht",
            "initial_state": False, "mode": "restart",
            "triggers": [{"trigger": "time", "at": day + ":00"},
                         {"trigger": "time", "at": evening + ":00"},
                         {"trigger": "homeassistant", "event": "start"}],
            "actions": [{"action": "input_select.select_option", "target": {"entity_id": night},
                         "data": {"option": profile}}],
        })
    meals = opts.get("meal_calendars") or []
    if not isinstance(meals, list) or len(meals) > 16:
        raise ConfigError("Höchstens 16 Essenskalender konfigurieren")
    if meals:
        target = optional_entity(opts, "meal_entity", {"input_text"})
        if not target:
            raise ConfigError("Essensplanung benötigt einen input_text")
        ids = [optional_entity({"id": c}, "id", {"calendar"}) for c in meals]
        if not all(ids) or len(set(ids)) != len(ids):
            raise ConfigError("Essenskalender fehlen oder sind doppelt")
        value = ("{% set ns = namespace(names=[]) %}"
                 "{% for calendar in meals %}{% for event in meals[calendar].events %}"
                 "{% if event.summary and event.summary not in ns.names %}"
                 "{% set ns.names = ns.names + [event.summary] %}{% endif %}"
                 "{% endfor %}{% endfor %}"
                 "{{ now().date().isoformat() ~ '|' ~ (ns.names | join(' / ') | truncate(230, true, '…')) if ns.names else '' }}")
        automations.append({
            "id": "fd_essensplanung", "alias": "FamilienDashboard – Essensplanung",
            "initial_state": False, "mode": "restart",
            "triggers": [{"trigger": "homeassistant", "event": "start"},
                         {"trigger": "time_pattern", "minutes": "/15"}],
            "actions": [
                {"action": "calendar.get_events", "target": {"entity_id": ids},
                 "data": {"start_date_time": "{{ today_at() }}", "end_date_time": "{{ today_at() + timedelta(days=1) }}"},
                 "response_variable": "meals"},
                {"action": "input_text.set_value", "target": {"entity_id": target}, "data": {"value": value}},
            ],
        })
    delay=opts.get("return_after_minutes",0)
    if type(delay) is not int or not 0<=delay<=60:
        raise ConfigError("Rückkehr: 0–60 Minuten")
    if delay:
        active=optional_entity(opts,"browser_activity_entity",{"binary_sensor"})
        path=optional_entity(opts,"browser_path_entity",{"sensor"})
        # Require a known bell signal to avoid navigating immediately around a ring.
        if not active or not path or not doorbell or not re.fullmatch(r"[A-Za-z0-9_-]+",browser):
            raise ConfigError("Rückkehr benötigt Browser-ID, Aktivitäts-/Pfadsensor und Klingelkontakt")
        if delay<3 or delay*60 <= opts.get("camera_timeout_seconds",30):
            raise ConfigError("Rückkehr frühestens nach 3 Minuten und nach dem Kamera-Timeout")
        base="/"+route(opts)
        automations.append({
            "id":"fd_kalender_rueckkehr","alias":"FamilienDashboard – Zurück zum Kalender",
            "initial_state":False,"mode":"single",
            "triggers":[{"trigger":"state","entity_id":active,"to":"off","for":{"minutes":delay}}],
            "conditions":[{"condition":"state","entity_id":active,"state":"off"},
                {"condition":"state","entity_id":doorbell,"state":"off","for":{"minutes":delay}},
                {"condition":"template","value_template":"{{ states('"+path+"') in ['"+base+"/monat', '"+base+"/einkauf'] }}"}],
            "actions":[{"action":"browser_mod.navigate","data":{"browser_id":[browser],"path":base+"/kalender"}}],
        })
    if opts.get("export_helpers", False):
        # Explicit opt-in; IDs are taken from the local options, never guessed.
        # Export only. Existing HA helpers must not be redefined.
        for key, domain, name, icon in [
            ("mail_entity", "input_boolean", "Neue Post", "mdi:mailbox-up"),
            ("laundry_entity", "input_boolean", "Wäsche fertig", "mdi:washing-machine"),
            ("meal_entity", "input_text", "Essensplanung", "mdi:silverware-fork-knife"),
            ("night_mode_entity", "input_select", "Anzeigemodus", "mdi:weather-night"),
        ]:
            entity = opts.get(key) or ""
            if not isinstance(entity, str) or not entity.startswith(domain + "."):
                continue
            entity = optional_entity(opts, key, {domain})
            attributes = {"name": name, "icon": icon}
            if domain == "input_text": attributes["max"] = 255
            if domain == "input_select": attributes["options"] = ["tag", "nacht"]
            bucket = result.setdefault(domain, {})
            entity_id = entity.split(".", 1)[1]
            if entity_id in bucket:
                raise ConfigError("Helfer-Entität doppelt konfiguriert")
            bucket[entity_id] = attributes
    if automations:
        result["automation"] = automations
    if not result:
        raise ConfigError("Keine optionalen Zusatzfunktionen konfiguriert")
    return ("# Optionales FamilienDashboard-Paket. Nur nach Prüfung installieren.\n"
            "# Vorhandene Klingel-/Nacht-/Essensautomationen nicht doppeln.\n"
            "# Neue Automationen starten deaktiviert; keine Alexa-Steuerung.\n" +
            yaml.safe_dump(result, allow_unicode=True, sort_keys=False, width=1000)).encode()
