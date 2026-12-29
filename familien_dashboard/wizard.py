"""Server-rendered setup; no external JavaScript, no secret data sent out."""
import html
import re
from renderer import ConfigError, render, optional_entity, route
from support import support_package

COLORS=["#a47ae2","#cca6ac","#f691b2","#fad165","#b3dc6c","#60a5fa","#34d399","#fb923c",
        "#a78bfa","#22d3ee","#f472b6","#c4b5fd","#94a3b8","#fbbf24","#4ade80","#fca5a5"]
FIELDS=[
 ("birthday_calendar","Geburtstage",{"calendar"}),("holiday_calendar","Feiertage",{"calendar"}),
 ("vacation_calendar","Ferien",{"calendar"}),("waste_calendar","Müllabfuhr",{"calendar"}),
 ("stable_calendar","Stalldienst",{"calendar"}),("stable_completed_entity","Stalldienst erledigt",{"sensor"}),
 ("temperature_entity","Außentemperatur",{"sensor"}),("wind_entity","Wind (km/h)",{"sensor"}),
 ("rain_entity","Regenrate (mm/h)",{"sensor"}),("rain_today_entity","Niederschlag heute (mm)",{"sensor"}),
 ("mail_entity","Neue Post",{"binary_sensor","input_boolean"}),("laundry_entity","Wäsche fertig",{"binary_sensor","input_boolean"}),
 ("meal_entity","Essensplanung",{"input_text","sensor"}),("shopping_entity","Einkaufsliste",{"todo"}),
 ("night_mode_entity","Tag-/Nachtprofil",{"input_select","sensor"}),("camera_entity","Eingangskamera",{"camera"}),
 ("doorbell_entity","Klingelkontakt",{"binary_sensor"}),("browser_activity_entity","Browser-Aktivität",{"binary_sensor"}),
 ("browser_path_entity","Browser-Pfad",{"sensor"})]
TEXT=[("title","Dashboard-Titel"),("dashboard_slug","Eigener Dashboard-Pfad"),("browser_id","Browser Mod ID"),
      ("wallpanel_user","WallPanel-Benutzer"),("display_name","Kiosk-Benutzername"),
      ("day_start","Tag ab (HH:MM)"),("night_start","Nacht ab (HH:MM)")]
NUM=[("reminder_minutes","Terminerinnerungen (Minuten, 0 = aus)",0,240),
     ("camera_timeout_seconds","Kameradauer (Sekunden)",5,180),
     ("return_after_minutes","Zurück nach Inaktivität (Minuten, 0 = aus)",0,60)]
BOOL=[("weather_warnings","Wetterwarnungen"),("night_schedule","Nacht-Zeitplan exportieren"),
      ("export_helpers","Neue Helfer exportieren (nur nicht vorhandene)"),
      ("refresh_echo","Echo nach bestätigtem Update neu laden"),("keep_silk_open","Externe Silk-Keepalive-Seite laden")]

def inventory(states):
    result={}
    domains=set().union(*(row[2] for row in FIELDS))
    if not isinstance(states,list): raise ConfigError("Entitäten nicht verfügbar")
    for item in states:
        if not isinstance(item,dict): continue
        eid=item.get("entity_id","")
        if not isinstance(eid,str) or not re.fullmatch(r"[a-z0-9_]+\.[a-z0-9_]+",eid) or eid.split(".")[0] not in domains: continue
        attrs=item.get("attributes") or {}
        name=attrs.get("friendly_name") or eid if isinstance(attrs,dict) else eid
        result[eid]=str(name)[:120]
    return result

def suggest(base, entities):
    data=dict(base)
    data["dashboard_slug"]="dashboard-familienkalender-app"
    rules={"birthday_calendar":r"geburtstag|birthday","holiday_calendar":r"feiertag|public.holiday",
           "vacation_calendar":r"ferien|vacation","waste_calendar":r"m.llabfuhr|waste|abfall",
           "stable_calendar":r"stalldienst|h.hnerdienst"}
    for field,pattern in rules.items():
        matches=[e for e,n in entities.items() if e.startswith("calendar.") and re.search(pattern,e+" "+n,re.I)]
        if not data.get(field) and len(matches)==1: data[field]=matches[0]
    # Only unique plausible matches. Ambiguous devices stay unselected.
    optional_patterns={
        "temperature_entity":r"au.entemperatur|outside.temperature|outdoor.temperature",
        "wind_entity":r"wind.speed|windgeschwindigkeit",
        "rain_entity":r"precipitation.rate|regenrate|niederschlagsrate",
        "rain_today_entity":r"precipitation.today|rain.today|niederschlag.heute|regen.heute",
        "shopping_entity":r"shopping|einkauf",
        "camera_entity":r"eingang|haust.r|front.door",
        "mail_entity":r"neue.post|briefkasten",
        "laundry_entity":r"w.sche.fertig|laundry.done",
        "meal_entity":r"essensplanung|heute.essen",
        "night_mode_entity":r"anzeigemodus|esszimmer.modus",
    }
    for field,_,domains in FIELDS:
        pattern=optional_patterns.get(field)
        if not pattern or data.get(field): continue
        matches=[e for e,n in entities.items() if e.split(".")[0] in domains and re.search(pattern,e+" "+n,re.I)]
        if len(matches)==1 and (field!="camera_entity" or data.get("browser_id")): data[field]=matches[0]
    # Camera is only a suggestion; the user must enter the target browser or deselect it.
    excluded={data.get(k) for k in rules}
    excluded.update(e for e,n in entities.items() if e.startswith("calendar.") and
                    any(re.search(p,e+" "+n,re.I) for p in rules.values()))
    if not data.get("calendars"):
        # Suggestions, never activated automatically. The user confirms selection.
        data["calendars"]=[{"entity":e,"name":n[:40],"color":COLORS[i]}
            for i,(e,n) in enumerate([(e,n) for e,n in sorted(entities.items()) if e.startswith("calendar.") 
            and e not in excluded and not re.search(r"mealie|mittag|abendessen|lunch|dinner|essen",e+" "+n,re.I)][:16])]
    return data

def parse(form, existing, entities):
    def one(name,default=""):
        values=form.get(name,[default])
        if len(values)!=1: raise ConfigError("Doppelte Formularangabe")
        return values[0]
    data=dict(existing)
    for k,_ in TEXT: data[k]=one(k)
    for k,_,lo,hi in NUM:
        try: number=int(one(k))
        except ValueError: raise ConfigError("Ungültige Zahl: "+k)
        if not lo<=number<=hi: raise ConfigError("Ungültige Zahl: "+k)
        data[k]=number
    for k,_ in BOOL: data[k]=one(k)=="on"
    for k,_,domains in FIELDS: data[k]=optional_entity({k:one(k)},k,domains)
    data["meal_calendars"]=form.get("meal_calendars",[])
    calendars=[]
    for i in range(16):
        eid=one(f"cal_{i}")
        if eid:
            calendars.append({"entity":eid,"name":one(f"name_{i}") or entities.get(eid,eid)[:40],"color":one(f"color_{i}")})
    data["calendars"]=calendars
    if existing.get("storage_registered") and route(data)!=route(existing):
        raise ConfigError("Dashboard-Pfad nach Registrierung nicht änderbar")
    if data["browser_id"] and not re.fullmatch(r"[A-Za-z0-9_-]+",data["browser_id"]):
        raise ConfigError("Ungültige Browser-ID")
    render(data)
    if any(data.get(k) for k in ("camera_entity","doorbell_entity","night_schedule","meal_calendars","export_helpers","return_after_minutes")):
        support_package(data)
    return data

def markup(opts,entities,csrf,notice=""):
    e=lambda value:html.escape(str(value or ""),quote=True)
    def select(k,value,domains, multi=False):
        vals=set(value if multi else [value])
        options={eid:n for eid,n in entities.items() if eid.split(".")[0] in domains}
        for eid in vals:
            if eid and eid not in options: options[eid]=eid+" (nicht erkannt)"
        out="" if multi else '<option value="">Nicht verwenden</option>'
        for eid,n in sorted(options.items(),key=lambda x:x[1].casefold()):
            out+=f'<option value="{e(eid)}"{" selected" if eid in vals else ""}>{e(n)} – {e(eid)}</option>'
        return f'<select name="{k}"{" multiple size=4" if multi else ""}>{out}</select>'
    chunks=[
        '<h1>Einrichtungsassistent</h1>',
        '<p><a href="./">Zurück zum Status</a></p>',
        '<p>Kalender und Funktionen auswählen. Erst danach „Test-Dashboard erstellen“ auf der Statusseite drücken. Keine Änderung des bestehenden Dashboards.</p>',
        f'<p class="status">{e(notice)}</p>' if notice else "",
        f'<form class="wizard" method="post" action="./wizard"><input type="hidden" name="csrf" value="{e(csrf)}">',
        '<section class="panel"><h2>Anzeige</h2>']
    for k,label in TEXT[:2]:
        chunks.append(f'<label>{e(label)}<input name="{k}" value="{e(opts.get(k))}" required></label>')
    chunks.append('</section><section class="panel"><h2>Familienkalender</h2><p>Vorschläge prüfen; ungenutzte Zeilen auf „Nicht verwenden“ setzen.</p>')
    calendars=opts.get("calendars",[])
    for i in range(16):
        c=calendars[i] if i<len(calendars) else {}
        if not c: chunks.append(f'<details><summary>Weiteren Kalender hinzufügen ({i+1})</summary>')
        chunks.append(f'<div class="calendar"><label>Kalender {i+1}{select(f"cal_{i}",c.get("entity",""),{"calendar"})}</label><div class="pair"><label>Name<input name="name_{i}" maxlength="40" value="{e(c.get("name"))}" placeholder="Automatisch"></label><label>Farbe<input name="color_{i}" type="color" value="{e(c.get("color",COLORS[i]))}"></label></div></div>')
        if not c: chunks.append("</details>")
    chunks.append('</section><section class="panel"><h2>Weitere Funktionen</h2>')
    for k,label,domains in FIELDS:
        if k=="temperature_entity": chunks.append('<h3>Wetter</h3>')
        if k=="mail_entity": chunks.append('<h3>Haushalt</h3>')
        if k=="night_mode_entity": chunks.append('<h3>Echo und Kamera</h3>')
        chunks.append(f'<label>{e(label)}{select(k,opts.get(k,""),domains)}</label>')
    chunks.append(f'<label>Essenskalender (Mehrfachauswahl){select("meal_calendars",opts.get("meal_calendars",[]),{"calendar"},True)}</label>')
    for k,label in TEXT[2:]:
        chunks.append(f'<label>{e(label)}<input name="{k}" value="{e(opts.get(k))}"></label>')
    for k,label,lo,hi in NUM:
        chunks.append(f'<label>{e(label)}<input type="number" min="{lo}" max="{hi}" name="{k}" value="{e(opts.get(k,30 if k=="camera_timeout_seconds" else 0)) or "0"}" required></label>')
    for k,label in BOOL:
        chunks.append(f'<label class="check"><input type="checkbox" name="{k}"{" checked" if opts.get(k) else ""}>{e(label)}</label>')
    chunks.append('</section><button class="primary" type="submit">Einstellungen speichern</button></form>')
    return "".join(chunks)
