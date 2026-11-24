"""
On-screen door panel: http://127.0.0.1:8000/panel

Shows the door as the hardware would: lock state, red/green LEDs, relay pin,
ultrasonic distance, buzzer, the live camera view with face boxes and names,
and the latest access log. Buttons stand in for the sensor and exit button
(mock mode), so a laptop alone can demo the whole lock.

Localhost only by default. To watch it from a laptop while FaceKey runs on the
Pi: FLASK_HOST=0.0.0.0 and PANEL_KEY=<secret> in .env, then open
http://<pi-ip>:8000/panel?key=<secret>. The hardware buttons appear only in mock mode.
"""

from __future__ import annotations

from flask import Flask, Response, abort, jsonify, make_response, redirect, request

import config


def _allowed() -> bool:
    """Localhost always; other machines only with ?key=PANEL_KEY (remembered in a cookie)."""
    key = config.PANEL_KEY
    if key and (request.args.get("key") == key or request.cookies.get("facekey_key") == key):
        return True
    return request.remote_addr in ("127.0.0.1", "::1") and "X-Forwarded-For" not in request.headers


def register(app: Flask, hw, door, db=None, watcher=None, sim=None, desk=None) -> None:
    @app.get("/")
    def root():
        return redirect("/panel" + (f"?key={request.args['key']}" if "key" in request.args else ""))

    @app.get("/panel")
    def panel():
        if not _allowed():
            abort(404)
        resp = make_response(PANEL_HTML)
        resp.mimetype = "text/html"
        if config.PANEL_KEY and request.args.get("key") == config.PANEL_KEY:
            resp.set_cookie("facekey_key", config.PANEL_KEY, httponly=True, samesite="Strict")
        return resp

    @app.get("/api/state")
    def state():
        if not _allowed():
            abort(404)
        s = hw.status()
        events = []
        if db is not None:
            for e in db.recent_logs(6):
                events.append({"time": e.get("time", "")[11:19], "name": e.get("name") or "unknown",
                               "result": e.get("result", ""), "method": e.get("method", "")})
        pending = getattr(watcher, "pending_enroll", None) if watcher else None
        visitor = desk.approvals.latest_open() if desk is not None else None
        return jsonify({
            "locked": door.is_locked,
            "seconds_left": round(door.seconds_left(), 1),
            "relay": s["relay"], "relay_pin": s["relay_pin"], "relay_gpio": config.PIN_RELAY,
            "green": s["green_led"], "red": s["red_led"], "buzzer": s["buzzer"],
            "distance_cm": s["distance_cm"], "present": hw.someone_present(),
            "threshold_cm": config.DISTANCE_THRESHOLD_CM, "max_cm": config.SENSOR_MAX_DISTANCE_CM,
            "camera_on": bool(watcher and watcher.camera_on),
            "camera_status": watcher.status_text if watcher else "no camera",
            "enrolling": pending.name if pending else None,
            "visitor": ({"reason": visitor.reason, "name": visitor.name} if visitor else None),
            "known": watcher.recognizer.store.names() if watcher else [],
            "liveness": config.LIVENESS,
            "simulated": sim is not None,
            "events": events,
        })

    @app.get("/panel/frame.jpg")
    def frame():
        if not _allowed():
            abort(404)
        jpeg = watcher.want_preview() if watcher else None
        if not jpeg:
            return Response(status=204)
        return Response(jpeg, mimetype="image/jpeg", headers={"Cache-Control": "no-store"})


PANEL_HTML = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>FaceKey Door</title>
<style>
:root{--bg:#f3f4f6;--card:#fff;--ink:#15171c;--muted:#5d6472;--line:#e0e3e9;
--red:#e5484d;--green:#2f9e66;--amber:#f0a020;--blue:#3e63dd;--door:#8b5a3a;--door2:#6b4229;--frame:#545b66}
@media (prefers-color-scheme:dark){:root{--bg:#101215;--card:#191c21;--ink:#eceef2;--muted:#9aa1ad;
--line:#2a2f37;--door:#7a4e32;--door2:#5a3823;--frame:#3d434c}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
header{display:flex;flex-wrap:wrap;align-items:baseline;gap:6px 14px;padding:14px 24px;border-bottom:1px solid var(--line)}
header h1{font-size:22px;margin:0}
header .tag{color:var(--muted)}
#offline{margin-left:auto;color:var(--red);font-weight:700}
main{display:grid;grid-template-columns:minmax(260px,400px) 1fr;gap:20px;padding:20px 24px;max-width:1240px;margin:0 auto}
@media(max-width:860px){main{grid-template-columns:1fr;padding:16px}}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px}
h2{font-size:13px;text-transform:uppercase;letter-spacing:.07em;color:var(--muted);margin:0 0 10px}
.leds{display:flex;gap:26px;justify-content:center;margin:4px 0 16px}
.ledwrap{text-align:center;font-size:12px;color:var(--muted)}
.led{width:36px;height:36px;border-radius:50%;margin:0 auto 4px;background:#7a7f88;opacity:.25;transition:.2s}
.led.on.r{background:var(--red);opacity:1;box-shadow:0 0 22px var(--red)}
.led.on.g{background:var(--green);opacity:1;box-shadow:0 0 22px var(--green)}
.frame{border:12px solid var(--frame);border-bottom:none;border-radius:8px 8px 0 0;height:360px;position:relative;
background:#23262c;overflow:hidden}
.door{position:absolute;inset:0;background:linear-gradient(90deg,var(--door),var(--door2));transform-origin:left center;
transition:transform .7s ease;display:flex;align-items:center;justify-content:flex-end;padding-right:22px}
.door.open{transform:perspective(900px) rotateY(-58deg)}
.panelrect{position:absolute;inset:18px 18px auto 18px;height:120px;border:3px solid rgba(0,0,0,.18);border-radius:4px}
.panelrect.b{top:auto;bottom:18px;height:150px}
.handle{width:14px;height:64px;border-radius:7px;background:#d8bf8c;box-shadow:0 2px 4px rgba(0,0,0,.35)}
.state{font-size:36px;font-weight:800;text-align:center;margin-top:14px;letter-spacing:.03em}
.state.l{color:var(--red)}.state.u{color:var(--green)}
.sub{color:var(--muted);text-align:center;min-height:1.5em}
.hw{display:flex;justify-content:space-between;gap:8px;margin-top:12px;font-size:13px;color:var(--muted);flex-wrap:wrap}
.hw b{color:var(--ink)}
.right{display:grid;gap:16px;align-content:start}
.row{display:grid;grid-template-columns:1.25fr 1fr;gap:16px}
@media(max-width:860px){.row{grid-template-columns:1fr}}
.cam{aspect-ratio:4/3;background:#0c0e11;border-radius:10px;display:grid;place-items:center;color:#9aa1ad;
overflow:hidden;text-align:center;padding:12px;position:relative}
.cam img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
.camstatus{margin-top:8px;font-weight:600}
.dot{display:inline-block;width:10px;height:10px;border-radius:50%;background:#7a7f88;margin-right:6px;vertical-align:middle}
.dot.on{background:var(--red);animation:blink 1s infinite}
@keyframes blink{50%{opacity:.3}}
.big{font-size:30px;font-weight:800}
.meter{height:14px;border-radius:7px;background:var(--line);position:relative;margin:10px 0 6px}
.meter i{position:absolute;left:0;top:0;bottom:0;background:var(--blue);border-radius:7px;transition:width .3s}
.meter b{position:absolute;top:-5px;bottom:-5px;width:3px;background:var(--amber);border-radius:2px}
.small{font-size:13px;color:var(--muted)}
.buzz{margin-top:12px;font-weight:700}
.buzz.on{color:var(--amber);animation:blink .3s infinite}
.buttons{display:flex;flex-wrap:wrap;gap:10px}
button{font:inherit;font-weight:650;padding:12px 16px;border-radius:10px;border:1px solid var(--line);
background:var(--card);color:var(--ink);cursor:pointer}
button:hover{border-color:var(--blue)}
button.primary{background:var(--blue);color:#fff;border-color:var(--blue)}
ul{list-style:none;padding:0;margin:0}
li{display:flex;gap:10px;align-items:center;padding:7px 0;border-bottom:1px solid var(--line);font-size:14px}
li:last-child{border:none}
li time{color:var(--muted);font-variant-numeric:tabular-nums;min-width:62px}
.pill{margin-left:auto;padding:2px 9px;border-radius:999px;font-size:12px;font-weight:700;background:var(--line)}
.p-ok{background:rgba(47,158,102,.16);color:var(--green)}
.p-bad{background:rgba(229,72,77,.16);color:var(--red)}
.known{margin-top:10px}
.visitor{border-color:var(--amber);background:rgba(240,160,32,.12);font-weight:700;font-size:18px}
</style></head>
<body>
<header><h1>🔐 FaceKey</h1><span class="tag">Smart face-recognition door lock · prototype · SDG 11</span>
<span id="offline" hidden>⚠ FaceKey not running</span></header>
<main>
  <section class="card">
    <h2>Front door</h2>
    <div class="leds">
      <div class="ledwrap"><div id="red" class="led r"></div>Locked</div>
      <div class="ledwrap"><div id="green" class="led g"></div>Unlocked</div>
    </div>
    <div class="frame"><div id="door" class="door"><div class="panelrect"></div><div class="panelrect b"></div><div class="handle"></div></div></div>
    <div id="state" class="state l">LOCKED</div>
    <div id="sub" class="sub"></div>
    <div class="hw"><span>Relay <b id="relay">OFF</b></span><span>GPIO<span id="gpio">17</span> <b id="pin">HIGH</b></span><span>Solenoid <b id="sol">locked</b></span></div>
    <div id="buzz" class="buzz small">🔈 Buzzer quiet</div>
  </section>

  <section class="right">
    <div class="row">
      <div class="card">
        <h2><span id="camdot" class="dot"></span>Door camera</h2>
        <div class="cam" id="cam"><img id="camimg" alt="" hidden><span id="camtxt">Camera asleep: it wakes when someone comes within 50 cm</span></div>
        <div id="camstatus" class="camstatus small"></div>
      </div>
      <div class="card">
        <h2>Distance sensor</h2>
        <div><span id="dist" class="big">—</span> <span class="small">cm</span></div>
        <div class="meter"><i id="bar"></i><b id="thr"></b></div>
        <div id="presence" class="small"></div>
        <div class="known small" id="known"></div>
      </div>
    </div>
    <div id="visitor" class="card visitor" hidden></div>
    <div class="card" id="simcard">
      <h2>Try it (simulates the hardware)</h2>
      <div class="buttons">
        <button class="primary" onclick="sim('n')">🚶 Person walks up</button>
        <button onclick="sim('f')">↩ Walks away</button>
        <button onclick="sim('w')">📷 Wake camera</button>
        <button onclick="sim('b')">🔘 Inside exit button</button>
        <button onclick="sim('l')">🔒 Lock now</button>
      </div>
    </div>
    <div class="card">
      <h2>Access log</h2>
      <ul id="events"><li class="small">No events yet</li></ul>
    </div>
  </section>
</main>
<script>
const $ = id => document.getElementById(id);
let lastUrl = null;
async function sim(cmd){ try{ await fetch('/debug/sim?cmd='+encodeURIComponent(cmd),{method:'POST'}); }catch(e){} tick(); }
function esc(s){ return String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])); }
async function frame(on){
  const img = $('camimg');
  if(!on){ img.hidden = true; $('camtxt').hidden = false; return; }
  try{
    const r = await fetch('/panel/frame.jpg', {cache:'no-store'});
    if(r.status === 200){
      const url = URL.createObjectURL(await r.blob());
      img.src = url; img.hidden = false; $('camtxt').hidden = true;
      if(lastUrl) URL.revokeObjectURL(lastUrl); lastUrl = url;
    } else { $('camtxt').textContent = 'Camera on…'; }
  }catch(e){}
}
function render(s){
  $('red').classList.toggle('on', s.red);
  $('green').classList.toggle('on', s.green);
  $('door').classList.toggle('open', !s.locked);
  const st = $('state'); st.textContent = s.locked ? 'LOCKED' : 'UNLOCKED'; st.className = 'state ' + (s.locked ? 'l' : 'u');
  $('sub').textContent = s.locked ? 'Solenoid unpowered: door held shut' : 'Re-locks automatically in ' + Math.ceil(s.seconds_left) + ' s';
  $('relay').textContent = s.relay; $('gpio').textContent = s.relay_gpio; $('pin').textContent = s.relay_pin;
  $('sol').textContent = s.locked ? 'locked' : 'released';
  const bz = $('buzz'); bz.textContent = s.buzzer ? '🔊 BUZZER' : '🔈 Buzzer quiet'; bz.className = 'buzz small' + (s.buzzer ? ' on' : '');
  $('dist').textContent = Math.round(s.distance_cm);
  $('bar').style.width = Math.min(100, s.distance_cm / s.max_cm * 100) + '%';
  $('thr').style.left = (s.threshold_cm / s.max_cm * 100) + '%';
  $('presence').textContent = s.present ? '🚶 Someone at the door (< ' + s.threshold_cm + ' cm): camera woken' : 'Nobody near the door';
  $('known').textContent = s.known.length ? 'Enrolled faces: ' + s.known.join(', ') : 'No faces enrolled yet: send "enroll <name>" on Telegram';
  $('camdot').classList.toggle('on', s.camera_on);
  $('camstatus').textContent = s.enrolling ? '📸 Enrolling ' + s.enrolling + ': look at the camera' : (s.camera_on ? s.camera_status : '');
  frame(s.camera_on);
  $('simcard').hidden = !s.simulated;
  const v = $('visitor');
  if (s.visitor) {
    const why = {unknown:'Unknown visitor', guest_expired:'Guest pass expired', outside_hours:'Outside allowed hours',
                 no_liveness:'No blink: possible photo'}[s.visitor.reason] || s.visitor.reason;
    v.textContent = '⏳ ' + why + (s.visitor.name ? ' (' + s.visitor.name + ')' : '') + ': waiting for the owner on Telegram (✅ / ❌)';
    v.hidden = false;
  } else { v.hidden = true; }
  const ev = s.events.map(e => {
    const ok = ['granted','unlocked'].includes(e.result), bad = ['denied','unrecognized','timeout','alarm'].includes(e.result);
    return '<li><time>'+esc(e.time)+'</time><span>'+esc(e.name)+' <span class="small">· '+esc(e.method)+'</span></span>'+
           '<span class="pill '+(ok?'p-ok':bad?'p-bad':'')+'">'+esc(e.result)+'</span></li>';
  }).join('');
  $('events').innerHTML = ev || '<li class="small">No events yet</li>';
}
async function tick(){
  try{ const r = await fetch('/api/state', {cache:'no-store'}); render(await r.json()); $('offline').hidden = true; }
  catch(e){ $('offline').hidden = false; }
}
setInterval(tick, 400); tick();
</script>
</body></html>
"""
