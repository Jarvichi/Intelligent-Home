"""Header panel generators (heating, energy) for the floorplan card: SVG text, CSS text and live rules.

All entity ids, room names and asset urls come from the admin-imported config (see dashboard_gen).
Nothing here writes files, deploys or calls Home Assistant.
"""
import json
import re

ENTITY = re.compile(r'^[a-z][a-z0-9_]*\.[a-z0-9_]+$')
PATH = re.compile(r'^[a-z][a-z0-9_-]{0,63}$')
ICON = re.compile(r'^mdi:[a-z0-9-]{1,64}$')
ASSET_BASE = re.compile(r'^/local(/[A-Za-z0-9_-][A-Za-z0-9_.-]{0,63}){0,4}$')
FILE = re.compile(r'^[a-z][a-z0-9_-]{0,31}$')
W, M = 400, 14

HEAT_REQ = ('title', 'path', 'icon', 'asset_base', 'thermostat', 'boiler', 'boiler_today', 'schedule', 'rooms')
ENERGY_REQ = ('title', 'path', 'icon', 'asset_base', 'electricity', 'rates', 'gas', 'month_cost')
COMMON_OPT = ('version', 'css_version', 'file_name', 'base_css', 'max_columns')
HEAT_OPT = COMMON_OPT + ('default_schedule', 'boiler_label')
ENERGY_OPT = COMMON_OPT + ('saving_sessions', 'price_bands')
DEFAULT_SCHEDULE = [{'t': 360, 'c': 19}, {'t': 1110, 'c': 21}, {'t': 1260, 'c': 19}]

COMMON_CSS = """
.card rect, rect.card { fill: var(--cardbg); stroke: var(--line); stroke-width: 1; }
.label { font-size: 11px; font-weight: 800; letter-spacing: 1.6px; fill: var(--muted); }
.big { font-size: 30px; font-weight: 800; letter-spacing: -.8px; }
.sub { font-size: 12px; fill: var(--muted); }
.tap { cursor: pointer; }
"""

HEAT_CSS = """
/* fit the window on wide screens */
@media (min-aspect-ratio: 4/3) { svg { max-height: calc(100vh - 170px); max-width: 100%; width: auto !important; height: auto; display: block; margin: 0 auto; } }

.flame { font-size: 34px; }
.seg { stroke: none; } .seg.t19 { fill: color-mix(in srgb, var(--blue) 30%, var(--cardbg)); } .seg.t21 { fill: color-mix(in srgb, var(--amber) 75%, var(--cardbg)); }
.tick { stroke: var(--muted); stroke-width: 1; opacity: .6; } .seg.hide, .mk.hide { display: none; }
.tlab2 { font-size: 9.5px; fill: var(--muted); font-weight: 600; }
.nextlab { font-size: 11px; font-weight: 700; fill: var(--amber); }
.nowmk line { stroke: var(--red); stroke-width: 2; } .nowmk circle { fill: var(--red); }
.legend { font-size: 9px; fill: var(--muted); letter-spacing: .5px; }
.lg-cold { fill: var(--house-info,var(--info-color,#2b7bd6)); } .lg-cool { fill: var(--house-info,var(--info-color,#3aa6d8)); } .lg-ok { fill: var(--house-ok,var(--success-color,#30a46c)); } .lg-warm { fill: var(--house-warn,var(--warning-color,#f5a524)); }
.rt rect { stroke: none; }
.rt.cold rect { fill: color-mix(in srgb, var(--house-info,var(--info-color,#2b7bd6)) 22%, var(--cardbg)); } .rt.cool rect { fill: color-mix(in srgb, var(--house-info,var(--info-color,#3aa6d8)) 18%, var(--cardbg)); }
.rt.ok rect { fill: color-mix(in srgb, var(--house-ok,var(--success-color,#30a46c)) 18%, var(--cardbg)); } .rt.warm rect { fill: color-mix(in srgb, var(--house-warn,var(--warning-color,#f5a524)) 24%, var(--cardbg)); }
.rt.hot rect { fill: color-mix(in srgb, var(--house-bad,var(--error-color,#e5484d)) 24%, var(--cardbg)); } .rt.off rect, .rt.neutral rect { fill: var(--soft); }
.rn { font-size: 12px; font-weight: 700; }
.rtemp { font-size: 24px; font-weight: 800; letter-spacing: -.6px; }
.rtgt { font-size: 10.5px; fill: var(--muted); font-weight: 600; }
.rfl { font-size: 16px; fill: var(--house-ok,var(--success-color,#2a8a57)); font-weight: 800; }
.rt.cold .rtemp { fill: var(--house-info,var(--info-color,#2b7bd6)); } .rt.warm .rtemp { fill: var(--house-warn,var(--warning-color,#c47a00)); } .rt.hot .rtemp { fill: var(--house-bad,var(--error-color,#d9443a)); } .rt.ok .rtemp { fill: var(--house-ok,var(--success-color,#2a8a57)); }
"""

ENERGY_CSS = """
.price { font-size: 44px; font-weight: 800; letter-spacing: -1.5px; }
.demand { font-size: 22px; font-weight: 800; }
.band rect { fill: var(--soft); } .band text { font-size: 11px; font-weight: 800; letter-spacing: 1.2px; }
.band.cheap rect { fill: var(--house-ok,var(--success-color,#30a46c)); } .band.normal rect { fill: var(--house-warn,var(--warning-color,#f5a524)); } .band.peak rect { fill: var(--house-bad,var(--error-color,#e5484d)); }
.band.cheap text, .band.peak text { fill: #fff; } .band.normal text { fill: #3b2500; }
.ss rect { fill: #e93d82; } .ss text { fill: #fff; font-size: 13px; font-weight: 700; } .ss.hide { display: none; }
.tl { font-size: 8.5px; font-weight: 800; letter-spacing: 1px; fill: var(--muted); }
.tv { font-size: 19px; font-weight: 800; }
.ts { font-size: 10px; fill: var(--muted); }
.grid { stroke: var(--line); stroke-width: 1; }
.axis { font-size: 9px; fill: var(--muted); }
.cheap { font-size: 10.5px; font-weight: 700; fill: var(--house-ok,var(--success-color,#30a46c)); }
.bar { fill: var(--soft); } .bar.cheap { fill: var(--house-ok,var(--success-color,#30a46c)); } .bar.normal { fill: var(--house-warn,var(--warning-color,#f5a524)); } .bar.peak { fill: var(--house-bad,var(--error-color,#e5484d)); } .bar.none { display: none; }
.bar.cur { stroke: var(--ink); stroke-width: 1.5; }
"""


def _text(value, limit=60, empty=False):
    return isinstance(value, str) and len(value) <= limit and (empty or bool(value.strip()))


def _entity(value):
    return isinstance(value, str) and len(value) <= 255 and bool(ENTITY.fullmatch(value))


def _int(value, low, high):
    return isinstance(value, int) and not isinstance(value, bool) and low <= value <= high


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and -1000 <= value <= 1000


def _entity_map(value, keys):
    return isinstance(value, dict) and set(value) == set(keys) and all(_entity(v) for v in value.values())


def _base_valid(p, required, optional):
    if not isinstance(p, dict) or not set(required) <= set(p) <= set(required) | set(optional):
        return False
    base = p['asset_base']
    return (_text(p['title'], 120) and bool(PATH.fullmatch(str(p['path']))) and bool(ICON.fullmatch(str(p['icon'])))
            and isinstance(base, str) and bool(ASSET_BASE.fullmatch(base)) and '..' not in base
            and _int(p.get('version', 1), 0, 100000000) and _int(p.get('css_version', 1), 0, 100000000)
            and _int(p.get('max_columns', 4), 1, 6)
            and isinstance(p.get('file_name', 'panel'), str) and bool(FILE.fullmatch(p.get('file_name', 'panel')))
            and _text(p.get('base_css', ''), 20000, empty=True))


def _room_valid(room):
    """Three kinds: radiator/floor room (climates + target), floor room (target 'self'), sensor room (sensor + shared climate)."""
    if not isinstance(room, dict) or not _text(room.get('name'), 30):
        return False
    if set(room) == {'name', 'climates', 'target'}:
        climates = room['climates']
        return (isinstance(climates, list) and 1 <= len(climates) <= 8 and all(_entity(c) for c in climates)
                and (room['target'] == 'self' or _entity(room['target'])))
    return set(room) == {'name', 'sensor', 'climate'} and _entity(room['sensor']) and _entity(room['climate'])


def heat_valid(p):
    if not _base_valid(p, HEAT_REQ, HEAT_OPT):
        return False
    if not all(_entity(p[k]) for k in ('thermostat', 'boiler', 'boiler_today', 'schedule')):
        return False
    if not _text(p.get('boiler_label', 'BOILER'), 30):
        return False
    schedule = p.get('default_schedule', DEFAULT_SCHEDULE)
    if not (isinstance(schedule, list) and 2 <= len(schedule) <= 6 and all(
            isinstance(s, dict) and set(s) == {'t', 'c'} and _int(s['t'], 0, 1439) and _number(s['c']) for s in schedule)):
        return False
    return isinstance(p['rooms'], list) and 1 <= len(p['rooms']) <= 30 and all(_room_valid(r) for r in p['rooms'])


def energy_valid(p):
    if not _base_valid(p, ENERGY_REQ, ENERGY_OPT):
        return False
    bands = p.get('price_bands', [15, 28])
    if not (isinstance(bands, list) and len(bands) == 2 and all(_number(b) for b in bands) and bands[0] < bands[1]):
        return False
    if 'saving_sessions' in p and not _entity_map(p['saving_sessions'], ('calendar', 'event')):
        return False
    return (_entity_map(p['electricity'], ('rate', 'demand', 'cost', 'consumption'))
            and _entity_map(p['rates'], ('current_day', 'next_day'))
            and _entity_map(p['gas'], ('cost', 'consumption')) and _entity(p['month_cost']))


def _rule(rules, element, js, kind='text_set', entity=None, entities=None, tap=False):
    r = {'element': element, 'tap_action': tap,
         'state_action': {'action': 'call-service', 'service': 'floorplan.' + kind, 'service_data': '>\n' + js}}
    if entities:
        r['entities'] = entities
    else:
        r['entity'] = entity or 'sun.sun'
    rules.append(r)


def _esc(value):
    return str(value).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def _state(entity):
    return "hass.states['" + entity + "']"


_BAND = " var b=isNaN(cur)?'off':isNaN(tg)?'neutral':cur<tg-1.5?'cold':cur<tg-0.5?'cool':cur<=tg+1?'ok':cur<=tg+3?'warm':'hot'; return 'rt tap '+b;"


def _heat(p):
    """(svg text, rules)."""
    boiler, today, schedule, thermostat = p['boiler'], p['boiler_today'], p['schedule'], p['thermostat']
    rooms = p['rooms']
    grid_rows = (len(rooms) + 1) // 2
    height = 222 + grid_rows * 76
    o = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d">' % (W, height)]
    rules = []
    o.append(f'<g id="hp_boiler" class="card tap"><rect x="{M}" y="8" width="{W-2*M}" height="176" rx="18"/></g>')
    o.append(f'<text class="label" x="{M+16}" y="32">{_esc(p.get("boiler_label", "BOILER"))}</text>')
    o.append(f'<text id="hp_state" class="big" x="{M+16}" y="68"></text>')
    o.append(f'<text id="hp_sub" class="sub" x="{M+16}" y="90"></text>')
    o.append(f'<text id="hp_flame" class="flame" x="{W-M-18}" y="72" text-anchor="end"></text>')
    x0, x1, ty = M + 16, W - M - 16, 128
    span = x1 - x0
    default = ','.join('{t:%d,c:%s}' % (s['t'], json.dumps(s['c'])) for s in p.get('default_schedule', DEFAULT_SCHEDULE))
    sched = ("var f=" + _state(schedule) + "; var L=(f&&f.attributes&&f.attributes.schedule&&f.attributes.schedule.length>1)?f.attributes.schedule:[" + default + "];"
             " L=L.slice(0,6);"
             " function hm(m){return ('0'+Math.floor(m/60)).slice(-2)+':'+('0'+m%60).slice(-2);} function dg(c){c=Math.round(c*2)/2; return (c%1===0?c.toFixed(0):c.toFixed(1))+'\\u00b0';}"
             " var mn=Math.min.apply(null,L.map(function(s){return s.c;})), mx=Math.max.apply(null,L.map(function(s){return s.c;}));")
    ns = [schedule]
    o.append(f'<clipPath id="hp_clip"><rect x="{x0}" y="{ty}" width="{span}" height="14" rx="4"/></clipPath><g clip-path="url(#hp_clip)">')
    for j in range(7):
        o.append(f'<rect id="hp_sg{j}" class="seg hide" x="0" y="{ty}" width="1" height="14"/>')
        cj = f"var c=({j}===0?L[L.length-1]:L[{j-1}]||L[0]).c; "
        _rule(rules, f'hp_sg{j}', sched + cj + f"return {j}<=L.length?('seg '+((mx>mn&&c>=(mn+mx)/2)?'t21':'t19')):'seg hide';", kind='class_set', entities=ns)
        _rule(rules, f'hp_sg{j}', sched + f"var a={j}===0?0:(L[{j-1}]||{{t:0}}).t; var b={j}<L.length?L[{j}].t:1440; return 'transform: translateX('+({x0}+{span}*a/1440).toFixed(1)+'px) scaleX('+({span}*Math.max(b-a,0)/1440).toFixed(2)+')';", kind='style_set', entities=ns)
    o.append('</g>')
    for i in range(6):
        o.append(f'<g id="hp_mk{i}" class="mk hide"><line class="tick" x1="0" y1="{ty-4}" x2="0" y2="{ty+18}"/>'
                 f'<text id="hp_tl{i}" class="tlab2" x="0" y="{ty+32}" text-anchor="middle"></text></g>')
        _rule(rules, f'hp_mk{i}', sched + f"return {i}<L.length?'mk':'mk hide';", kind='class_set', entities=ns)
        _rule(rules, f'hp_mk{i}', sched + f"var m=L[{i}]?L[{i}].t:0; var x={x0}+{span}*m/1440; x=Math.max({x0}+22,Math.min({x1}-22,x)); return 'transform: translateX('+x.toFixed(1)+'px)';", kind='style_set', entities=ns)
        _rule(rules, f'hp_tl{i}', sched + f"return L[{i}]?hm(L[{i}].t)+' '+dg(L[{i}].c):'';", entities=ns)
    o.append(f'<text class="label" x="{M+16}" y="{ty-12}">SCHEDULE · OBSERVED</text>')
    o.append(f'<text id="hp_next" class="nextlab" x="{W-M-16}" y="{ty-12}" text-anchor="end"></text>')
    o.append(f'<g id="hp_now" class="nowmk"><line x1="0" y1="{ty-6}" x2="0" y2="{ty+20}"/><circle cx="0" cy="{ty-6}" r="3.5"/></g>')
    on = "var b=" + _state(boiler) + "; return (b&&b.state==='on')?"
    _rule(rules, 'hp_state', on + "'Heating':'Boiler off';", entities=[boiler])
    _rule(rules, 'hp_flame', on + "'\\uD83D\\uDD25':'\\uD83D\\uDCA4';", entities=[boiler])
    _rule(rules, 'hp_sub', "var a=entity.attributes; var t=" + _state(today) + "; var m=t?Math.round(parseFloat(t.state)*60):0;"
          " return 'Hall '+(typeof a.current_temperature==='number'?a.current_temperature.toFixed(1)+'\\u00b0':'\\u2013')+' \\u2192 set to '+Math.round(a.temperature||0)+'\\u00b0  \\u00b7  ran '+(isNaN(m)?0:m)+' min today';", entity=thermostat)
    _rule(rules, 'hp_next', sched + "var d=new Date(); var n=d.getHours()*60+d.getMinutes(); var nx=L.filter(function(s){return s.t>n;})[0]||L[0]; return 'next '+dg(nx.c)+' at '+hm(nx.t);", entities=ns)
    _rule(rules, 'hp_now', f"var d=new Date(); var n=d.getHours()*60+d.getMinutes(); return 'transform: translateX('+({x0}+{span}*n/1440).toFixed(1)+'px)';", kind='style_set')
    rules.append({'element': 'hp_boiler', 'tap_action': {'action': 'more-info', 'entity': thermostat}})

    o.append(f'<text class="label" x="{M+4}" y="212">ROOMS</text>')
    o.append(f'<text class="legend" x="{W-M-4}" y="212" text-anchor="end"><tspan class="lg-cold">■</tspan> cold  <tspan class="lg-cool">■</tspan> cool  <tspan class="lg-ok">■</tspan> ok  <tspan class="lg-warm">■</tspan> warm</text>')
    cw, ch = (W - 2 * M - 10) / 2, 66
    for i, room in enumerate(rooms):
        x = M + (i % 2) * (cw + 10)
        y = 222 + (i // 2) * (ch + 10)
        o.append(f'<g id="hp_r{i}" class="rt off tap"><rect x="{x:.1f}" y="{y}" width="{cw:.1f}" height="{ch}" rx="16"/>'
                 f'<text class="rn" x="{x+14:.1f}" y="{y+22}">{_esc(room["name"])}</text>'
                 f'<text id="hp_r{i}_t" class="rtemp" x="{x+14:.1f}" y="{y+52}"></text>'
                 f'<text id="hp_r{i}_g" class="rtgt" x="{x+cw-14:.1f}" y="{y+52}" text-anchor="end"></text>'
                 f'<text id="hp_r{i}_f" class="rfl" x="{x+cw-12:.1f}" y="{y+24}" text-anchor="end"></text></g>')
        if 'climates' in room:
            climates, target = room['climates'], room['target']
            own = target == 'self'
            common = ("var cs=" + json.dumps(climates) + ".map(function(e){return hass.states[e];}).filter(function(s){return s&&s.state!=='unavailable'&&typeof s.attributes.current_temperature==='number';});"
                      " var cur=cs.length?cs.reduce(function(a,s){return a+s.attributes.current_temperature;},0)/cs.length:NaN; var t=" + _state(target) + "; var tg="
                      + ("(cs[0]?parseFloat(cs[0].attributes.temperature):NaN);" if own else "t?parseFloat(t.state):NaN;")
                      + " var heating=cs.some(function(s){return s.attributes.hvac_action==='heating';});")
            ents = climates + ([] if own else [target])
            _rule(rules, f'hp_r{i}', common + _BAND, kind='class_set', entities=ents)
            _rule(rules, f'hp_r{i}_t', common + " return isNaN(cur)?'offline':cur.toFixed(1)+'\\u00b0';", entities=ents)
            _rule(rules, f'hp_r{i}_g', common + " return isNaN(tg)?'':'target '+Math.round(tg*2)/2+'\\u00b0';", entities=ents)
            # Floor thermostats can report 'cooling' when warm enough, so any live one earns the tick.
            closed = " if(cs.length) return '\\u2713';" if own else " if(cs.length&&cs.every(function(s){return s.attributes.hvac_action==='idle';})) return '\\u2713';"
            _rule(rules, f'hp_r{i}_f', common + " if(heating) return '\\uD83D\\uDD25';" + closed + " return '';", entities=ents)
            tap = climates[0]
        else:
            sensor, climate = room['sensor'], room['climate']
            js = ("var s=" + _state(sensor) + "; var cur=s?parseFloat(s.state):NaN; var k=" + _state(climate) + ";"
                  " var tg=k?parseFloat(k.attributes.temperature):NaN; var heating=!!(k&&k.attributes.hvac_action==='heating');")
            ents = [sensor, climate]
            _rule(rules, f'hp_r{i}', js + _BAND, kind='class_set', entities=ents)
            _rule(rules, f'hp_r{i}_t', js + " return isNaN(cur)?'\\u2013':cur.toFixed(1)+'\\u00b0';", entities=ents)
            _rule(rules, f'hp_r{i}_g', js + " return isNaN(tg)?'':'floor target '+Math.round(tg*2)/2+'\\u00b0';", entities=ents)
            _rule(rules, f'hp_r{i}_f', js + " if(heating) return '\\uD83D\\uDD25'; return (k&&k.state!=='unavailable')?'\\u2713':'';", entities=ents)
            tap = climate
        rules.append({'element': f'hp_r{i}', 'tap_action': {'action': 'more-info', 'entity': tap}})
    o.append('</svg>')
    return '\n'.join(o), rules


_SESSION_JS = (
    "var cal=hass.states['__CAL__']; var ev=hass.states['__EV__']; "
    "function pd(x){var p=String(x).split(/[- :T]/); return new Date(+p[0],p[1]-1,+p[2],+p[3],+p[4]);} "
    "function hm(d){return (d.getHours()<10?'0':'')+d.getHours()+':'+(d.getMinutes()<10?'0':'')+d.getMinutes();} "
    "var now=(typeof TEST_NOW!=='undefined')?TEST_NOW:new Date(); var S=null; "
    "var J=(ev&&ev.attributes.joined_events)||[]; "
    "if(cal&&cal.attributes.start_time){var st=pd(cal.attributes.start_time), en=pd(cal.attributes.end_time); if(en>now&&(st-now)<36*3600000){S={st:st,en:en,joined:true,pts:null}; J.forEach(function(e){if(Math.abs(new Date(e.start)-st)<60000) S.pts=e.octopoints_per_kwh;});}} "
    "if(!S&&ev){var av=(ev.attributes.available_events||[]).map(function(e){return {st:new Date(e.start),en:new Date(e.end),joined:false,pts:e.octopoints_per_kwh};}).filter(function(e){return e.en>now&&(e.st-now)<36*3600000;}); if(av.length) S=av[0];} "
    "var SST=''; "
    "if(S){var t0=new Date(now.getFullYear(),now.getMonth(),now.getDate()); var dd=Math.round((new Date(S.st.getFullYear(),S.st.getMonth(),S.st.getDate())-t0)/86400000); var day=dd<=0?'today':dd===1?'tomorrow':''; "
    " var pts=S.pts?' · '+S.pts+' pts/kWh':''; "
    " if(S.st<=now) SST='⚡ SAVING SESSION NOW · until '+hm(S.en)+pts; "
    " else if(S.joined) SST='⚡ Saving session '+day+' '+hm(S.st)+'–'+hm(S.en)+pts; "
    " else SST='⚡ Saving session '+day+' '+hm(S.st)+' — join in the app';} ")


def _energy(p):
    """(svg text, rules)."""
    el, gas, month = p['electricity'], p['gas'], p['month_cost']
    cheap, peak = (json.dumps(b) for b in p.get('price_bands', [15, 28]))
    rates = [p['rates']['current_day'], p['rates']['next_day']]
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} 474">']
    rules = []
    o.append(f'<g id="ep_now" class="card tap"><rect x="{M}" y="8" width="{W-2*M}" height="112" rx="18"/></g>')
    o.append(f'<text class="label" x="{M+16}" y="32">ELECTRICITY NOW</text>')
    o.append(f'<text id="ep_price" class="price" x="{M+16}" y="80"></text>')
    o.append(f'<g id="ep_band" class="band"><rect x="{W-M-104}" y="20" width="88" height="24" rx="12"/><text id="ep_band_t" x="{W-M-60}" y="36" text-anchor="middle"></text></g>')
    o.append(f'<text id="ep_next" class="sub" x="{M+16}" y="104"></text>')
    o.append(f'<text id="ep_demand" class="demand" x="{W-M-16}" y="80" text-anchor="end"></text>')
    o.append(f'<text class="sub" x="{W-M-16}" y="98" text-anchor="end">using now</text>')
    strip = f'<g id="ep_ss" class="ss hide"><rect x="{M+6}" y="88" width="{W-2*M-12}" height="26" rx="10"/><text id="ep_ss_t" x="{M+18}" y="105"></text></g>'
    tw = (W - 2 * M - 20) / 3
    for i, (tid, label) in enumerate([('ep_el', 'ELECTRICITY TODAY'), ('ep_gas', 'GAS TODAY'), ('ep_mon', 'ELECTRICITY MONTH')]):
        x = M + i * (tw + 10)
        o.append(f'<g class="card"><rect x="{x:.1f}" y="130" width="{tw:.1f}" height="68" rx="14"/></g>'
                 f'<text class="tl" x="{x+10:.1f}" y="148">{label}</text><text id="{tid}_v" class="tv" x="{x+10:.1f}" y="172"></text><text id="{tid}_s" class="ts" x="{x+10:.1f}" y="188"></text>')
    o.append(f'<g class="card"><rect x="{M}" y="208" width="{W-2*M}" height="258" rx="18"/></g>')
    o.append(f'<text class="label" x="{M+16}" y="232">PRICES · NEXT 24 HOURS</text>')
    o.append(f'<text id="ep_cheap" class="cheap" x="{W-M-16}" y="232" text-anchor="end"></text>')
    cx0, cx1, cb, chh = M + 34, W - M - 12, 424, 170
    bw = (cx1 - cx0) / 48
    for price in (10, 20, 30, 40):
        y = cb - chh * price / 45
        o.append(f'<line class="grid" x1="{cx0}" y1="{y:.1f}" x2="{cx1}" y2="{y:.1f}"/><text class="axis" x="{cx0-6}" y="{y+3:.1f}" text-anchor="end">{price}p</text>')
    for i in range(48):
        o.append(f'<rect id="ep_b{i}" class="bar" x="{cx0+i*bw+0.6:.1f}" y="{cb-chh}" width="{bw-1.2:.1f}" height="{chh}" rx="1.5"/>')
    ticks = (0, 12, 24, 36, 47)
    for j, i in enumerate(ticks):
        o.append(f'<text id="ep_x{j}" class="axis" x="{cx0+i*bw+bw/2:.1f}" y="{cb+16}" text-anchor="middle"></text>')
    o.append(f'<text class="axis" x="{cx0}" y="{cb+32}">▲ now</text>')
    pr = ("var ev=hass.states['" + rates[0] + "'], ev2=hass.states['" + rates[1] + "']; var R=((ev&&ev.attributes.rates)||[]).concat((ev2&&ev2.attributes.rates)||[]);"
          " var nw=Date.now(); var F=R.filter(function(r){return new Date(r.end).getTime()>nw;}).slice(0,48);"
          " function band(p){return p<" + cheap + "?'cheap':p<" + peak + "?'normal':'peak';} function hm(t){var d=new Date(t); return ('0'+d.getHours()).slice(-2)+':'+('0'+d.getMinutes()).slice(-2);}")
    for i in range(48):
        _rule(rules, f'ep_b{i}', pr + f" var r=F[{i}]; if(!r) return 'bar none'; return 'bar '+band(r.value_inc_vat*100)+({i}===0?' cur':'');", kind='class_set', entities=rates)
        rules[-1]['state_action'] = [rules[-1]['state_action'], {'action': 'call-service', 'service': 'floorplan.style_set', 'service_data': '>\n' + pr
                                     + f" var r=F[{i}]; var f=r?Math.max(0.03,Math.min(1,r.value_inc_vat*100/45)):0; return 'transform-box: fill-box; transform-origin: 50% 100%; transform: scaleY('+f.toFixed(3)+')';"}]
    for j, i in enumerate(ticks):
        _rule(rules, f'ep_x{j}', pr + f" var r=F[{i}]; return r?hm(r.start):'';", entities=rates)
    _rule(rules, 'ep_cheap', pr + " if(!F.length) return ''; var mn=Math.min.apply(null,F.map(function(r){return r.value_inc_vat;})); var i=F.findIndex(function(r){return r.value_inc_vat===mn;}); var j=i; while(j+1<F.length&&F[j+1].value_inc_vat===mn) j++;"
          " return 'cheapest '+hm(F[i].start)+'\\u2013'+hm(F[j].end)+' \\u00b7 '+(mn*100).toFixed(1)+'p';", entities=rates)
    now = 'var p=parseFloat(entity.state)*100; '
    _rule(rules, 'ep_price', now + "return isNaN(p)?'\\u2013':p.toFixed(1)+'p';", entity=el['rate'])
    _rule(rules, 'ep_band', now + "return 'band '+(p<" + cheap + "?'cheap':p<" + peak + "?'normal':'peak');", kind='class_set', entity=el['rate'])
    _rule(rules, 'ep_band_t', now + "return p<" + cheap + "?'CHEAP':p<" + peak + "?'NORMAL':'PEAK';", entity=el['rate'])
    _rule(rules, 'ep_next', pr + " var c=F[0]; if(!c) return ''; var ch=F.filter(function(r){return Math.abs(r.value_inc_vat-c.value_inc_vat)>0.0001;})[0]; return 'per kWh'+(ch?' \\u00b7 '+(ch.value_inc_vat*100).toFixed(1)+'p from '+hm(ch.start):'');", entities=rates)
    _rule(rules, 'ep_demand', "var w=parseFloat(entity.state); return isNaN(w)?'\\u2013':(w>=1000?(w/1000).toFixed(2)+' kW':Math.round(w)+' W');", entity=el['demand'])
    for element, source in (('ep_el', el), ('ep_gas', gas)):
        _rule(rules, element + '_v', "var c=" + _state(source['cost']) + "; return c?'\\u00a3'+parseFloat(c.state).toFixed(2):'\\u2013';", entities=[source['cost']])
        _rule(rules, element + '_s', "var k=" + _state(source['consumption']) + "; return k?parseFloat(k.state).toFixed(1)+' kWh':'';", entities=[source['consumption']])
    _rule(rules, 'ep_mon_v', "var a=" + _state(month) + "; return a?'\\u00a3'+parseFloat(a.state).toFixed(0):'\\u2013';", entities=[month])
    _rule(rules, 'ep_mon_s', "return '';", entities=[month])
    sessions = p.get('saving_sessions')
    if sessions:
        js = _SESSION_JS.replace('__CAL__', sessions['calendar']).replace('__EV__', sessions['event'])
        ents = [sessions['calendar'], sessions['event']]
        _rule(rules, 'ep_ss', js + " return S?'ss':'ss hide';", kind='class_set', entities=ents)
        _rule(rules, 'ep_ss_t', js + ' return SST;', entities=ents)
    rules.append({'element': 'ep_now', 'tap_action': {'action': 'more-info', 'entity': el['rate']}})
    if sessions:
        o.append(strip)
    o.append('</svg>')
    return '\n'.join(o), rules


def _assets(p, svg, css, default):
    name = p.get('file_name', default)
    return {name + '.svg': svg, name + '.css': p.get('base_css', '') + COMMON_CSS + css}


def heat_assets(p):
    return _assets(p, _heat(p)[0], HEAT_CSS, 'heatpanel')


def energy_assets(p):
    return _assets(p, _energy(p)[0], ENERGY_CSS, 'energy')


def _view(p, rules, default):
    name, version = p.get('file_name', default), p.get('version', 1)
    card = {'type': 'custom:floorplan-card', 'full_height': False, 'grid_options': {'columns': 'full'},
            'config': {'image': {'location': '%s/%s.svg?v=%d' % (p['asset_base'], name, version), 'cache': False},
                       'stylesheet': {'location': '%s/%s.css?v=%d' % (p['asset_base'], name, p.get('css_version', version)), 'cache': False},
                       'rules': rules}}
    return {'title': p['title'], 'path': p['path'], 'icon': p['icon'], 'type': 'sections', 'max_columns': p.get('max_columns', 4),
            'sections': [{'type': 'grid', 'column_span': 4, 'cards': [card]}], 'cards': []}


def heat_build(p):
    return _view(p, _heat(p)[1], 'heatpanel')


def energy_build(p):
    return _view(p, _energy(p)[1], 'energy')
