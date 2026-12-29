"""Generate a Lovelace dashboard exclusively from local configuration."""
from pathlib import Path
import re
import yaml
from jinja2 import Environment

TEMPLATE = Path(__file__).with_name("template.yaml")

class ConfigError(Exception):
    pass

def optional_entity(opts, key, domains):
    value = opts.get(key) or ""
    if not isinstance(value, str) or (value and not re.fullmatch(r"[a-z0-9_]+\.[a-z0-9_]+", value)):
        raise ConfigError(f"Ungültige Entitäts-ID: {key}")
    if value and value.split(".")[0] not in domains:
        raise ConfigError(f"Falscher Entitätstyp: {key}")
    return value

def clean_text(value, key, limit=80):
    if not isinstance(value, str) or len(value)>limit or any(ord(c)<32 for c in value):
        raise ConfigError(f"Ungültiger Text: {key}")
    return value

def route(opts):
    s=opts.get("dashboard_slug","dashboard-familienkalender")
    if not isinstance(s,str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)+",s):
        raise ConfigError("Dashboard-Pfad muss einen Bindestrich enthalten")
    return s

def walk(x, replace):
    if isinstance(x,dict):
        return {k:walk(v,replace) for k,v in x.items()}
    if isinstance(x,list):
        return [walk(v,replace) for v in x]
    if isinstance(x,str):
        for a,b in replace.items():
            x=x.replace(a,b)
        return x
    return x

def strings(x):
    if isinstance(x,dict):
        for v in x.values(): yield from strings(v)
    elif isinstance(x,list):
        for v in x: yield from strings(v)
    elif isinstance(x,str): yield x

def render(opts):
    d=yaml.safe_load(TEMPLATE.read_text())
    d["title"]=clean_text(opts.get("title","Familienkalender"),"title")
    if not d["title"]:
        raise ConfigError("Titel fehlt")
    slug=route(opts)
    calendar=[]
    seen=set()
    for c in opts.get("calendars",[]):
        entity=optional_entity(c,"entity",{"calendar"})
        name=clean_text(c.get("name",""),"Kalendername",40)
        color=c.get("color","")
        if not entity or not name or not isinstance(color,str) or not re.fullmatch(r"#[a-fA-F0-9]{6}",color):
            raise ConfigError("Kalender benötigt Name, Entität und Farbe #RRGGBB")
        if entity in seen: raise ConfigError("Kalender doppelt")
        seen.add(entity)
        calendar.append({"entity":entity,"name":name,"color":color})
    if not 1<=len(calendar)<=16:
        raise ConfigError("Mindestens einen und höchstens 16 Familienkalender konfigurieren")
    for field,name,color,icon in [
        ("birthday_calendar","Geburtstage","#e879f9","mdi:cake-variant"),
        ("holiday_calendar","Feiertage","#60a5fa","mdi:calendar-star"),
        ("vacation_calendar","Ferien","#2dd4bf","mdi:beach"),
    ]:
        entity=optional_entity(opts,field,{"calendar"})
        if entity:
            if entity in seen: raise ConfigError("Kalender doppelt")
            seen.add(entity)
            calendar.append({"entity":entity,"name":name,"color":color,"icon":icon})
    month=[x["entity"] for x in calendar]
    waste=optional_entity(opts,"waste_calendar",{"calendar"})
    stable=optional_entity(opts,"stable_calendar",{"calendar"})
    for entity,name,color,icon in [(waste,"Müllabfuhr","#888888","mdi:trash-can"),(stable,"Stalldienst","#fbbf24","mdi:egg")]:
        if entity:
            if entity in seen: raise ConfigError("Sonderkalender darf nicht doppelt enthalten sein")
            seen.add(entity)
            calendar.append({"entity":entity,"name":name,"color":color,"icon":icon,"hideInLegend":True})
    specs={
        "sensor.fd_temperature_placeholder":("temperature_entity",{"sensor"}),
        "sensor.fd_wind_placeholder":("wind_entity",{"sensor"}),
        "sensor.fd_rain_placeholder":("rain_entity",{"sensor"}),
        "sensor.fd_rain_today_placeholder":("rain_today_entity",{"sensor"}),
        "sensor.fd_completed_placeholder":("stable_completed_entity",{"sensor"}),
        "input_boolean.fd_mail_placeholder":("mail_entity",{"input_boolean","binary_sensor"}),
        "input_boolean.fd_laundry_placeholder":("laundry_entity",{"input_boolean","binary_sensor"}),
        "input_text.fd_meal_placeholder":("meal_entity",{"input_text","sensor"}),
        "todo.fd_shopping_placeholder":("shopping_entity",{"todo"}),
    }
    # Empty optional inputs use nonexistent neutral entities, never another live entity.
    replace={k:optional_entity(opts,field,domains) or k for k,(field,domains) in specs.items()}
    replace.update({"calendar.fd_waste_placeholder":waste or "calendar.fd_waste_placeholder",
                    "calendar.fd_stable_placeholder":stable or "calendar.fd_stable_placeholder",
                    "/dashboard-familienkalender/":"/"+slug+"/"})
    d=walk(d,replace)
    cards=d["views"][0]["cards"][0]["cards"]
    week=next(x for x in cards if x["type"]=="custom:week-planner-card")
    week["calendars"]=calendar
    week["card_mod"]["style"] += """
@media (max-width: 1100px) and (min-width: 640px) {
  .day { padding: 3px; }
  .day .date .number { font-size: clamp(29px, 3.8vw, 42px) !important; }
  .day .date .text { font-size: 12px !important; }
  .event { font-size: 13px; overflow-wrap: anywhere; }
}
"""
    d["views"][1]["cards"][0]["entities"]=month
    minutes=opts.get("reminder_minutes",0)
    if type(minutes) is not int or not 0<=minutes<=240: raise ConfigError("Erinnerung: 0–240 Minuten")
    if minutes:
        # Calendar entities expose their next event only; no all-day reminders.
        family=[c["entity"] for c in opts["calendars"]]
        import json
        footer=next(c for c in cards[1:] if c["type"]=="markdown")
        reminder=("{% for cal in "+json.dumps(family)+" %}"
                  "{% set start = as_timestamp(state_attr(cal,'start_time'), none) %}"
                  "{% set msg = state_attr(cal,'message') %}"
                  "{% if start is not none and msg and state_attr(cal,'all_day') == false "
                  "and ns.items | length < 6 and 0 < start - as_timestamp(now()) <= "+str(minutes*60)+" %}"
                  "{% set ns.items = ns.items + ['🔔 ' ~ (msg | truncate(42,true,'…')) ~ ' · ' ~ "
                  "(((start - as_timestamp(now())) / 60) | round(0,'ceil') | int | string) ~ ' Min.'] %}"
                  "{% endif %}{% endfor %}")
        # Compute reminder before final rendering, keeping the footer's existing height.
        footer["content"]=footer["content"].replace("{{ ns.items | join",reminder+"{{ ns.items | join")
    header=cards[0]["cards"]
    if not opts.get("weather_warnings",True):
        header[1]["content"]="&nbsp;"
    if not any(opts.get(k) for k in ("temperature_entity","wind_entity","rain_entity","rain_today_entity")):
        header[2]["content"]="&nbsp;"
    if not opts.get("keep_silk_open",False):
        cards[:]=[c for c in cards if c["type"]!="iframe"]
    if not opts.get("shopping_entity"):
        d["views"]=[v for v in d["views"] if v["path"]!="einkauf"]
    display=clean_text(opts.get("display_name") or "","display_name")
    user=clean_text(opts.get("wallpanel_user") or "","wallpanel_user")
    night=optional_entity(opts,"night_mode_entity",{"input_select","sensor"})
    if display:
        d["kiosk_mode"]["user_settings"][0]["users"]=[display]
    else:
        d.pop("kiosk_mode")
    if user:
        profile=d["wallpanel"]["profiles"].pop("user.fd_user_placeholder")
        d["wallpanel"]["profiles"]["user."+user]=profile
        if night:
            d["wallpanel"]["profile_entity"]=night
        else:
            d["wallpanel"].pop("profile_entity")
            for key in ("tag","nacht"): d["wallpanel"]["profiles"].pop(key,None)
    else:
        d.pop("wallpanel")
    for value in strings(d):
        if "{{" in value or "{%" in value or "{#" in value:
            Environment().parse(value)
    return yaml.safe_dump(d,allow_unicode=True,sort_keys=False,width=1000).encode()
