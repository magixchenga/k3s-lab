import hashlib, hmac, json, os, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ENV, VER = os.getenv("APP_ENV", "local"), os.getenv("VERSION", "v0")
POD, KEY = os.getenv("HOSTNAME", "local"), os.getenv("ADMIN_KEY", "")
FLAGS = os.getenv("FLAGS", "/flags/flags.json")
START = time.time()

def flags():
    try:
        with open(FLAGS) as f: return json.load(f)
    except (OSError, ValueError):
        return {"percent": 0, "broken": False}

def state():
    f = flags()
    def user(i):  # stable bucket: a user stays enrolled as the percentage grows
        on = int(hashlib.sha256(f"checkout:{i}".encode()).hexdigest(), 16) % 100 < f["percent"]
        return 2 if on and f["broken"] else int(on)
    return {"env": ENV, "version": VER, "pod": POD, "uptime": int(time.time() - START),
            "percent": f["percent"], "users": [user(i) for i in range(100)]}

PAGE = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Release control room</title><style>
:root{color-scheme:light dark;--bg:#f5f5f7;--card:#fff;--fg:#1d1d1f;--dim:#d2d2d7}
@media(prefers-color-scheme:dark){:root{--bg:#000;--card:#1c1c1e;--fg:#f5f5f7;--dim:#3a3a3c}}
body{margin:0;padding:24px;background:var(--bg);color:var(--fg);font:16px -apple-system,sans-serif}
main{max-width:640px;margin:auto}section{background:var(--card);border-radius:18px;padding:20px;margin:14px 0}
#grid{display:grid;grid-template-columns:repeat(10,1fr);gap:6px}#grid i{aspect-ratio:1;border-radius:50%;background:var(--dim)}
#grid .u1{background:#0a84ff}#grid .u2{background:#ff453a}
button{font:inherit;border:0;border-radius:99px;padding:10px 18px;background:#0a84ff;color:#fff}
</style><main><h1 id=title>Connecting...</h1>
<section><h3>Pods answering (last 10s)</h3><div id=pods></div><p><button id=crash>Crash a pod</button></p></section>
<section><h3 id=flag></h3><div id=grid></div><p>Grey: old checkout. Blue: new. Red: new and failing.</p></section></main>
<script>
const $=id=>document.getElementById(id), seen={};
async function tick(){
  try{
    const r=await fetch('/api/state',{cache:'no-store',signal:AbortSignal.timeout(3000)});
    if(!r.ok) throw 0;
    const s=await r.json();
    seen[s.pod]={...s,at:Date.now()};
    $('title').textContent=s.env+' · '+s.version;
    $('flag').textContent='New checkout: '+s.percent+'% of 100 test users';
    $('grid').replaceChildren(...s.users.map(u=>Object.assign(document.createElement('i'),{className:'u'+u})));
  }catch(e){$('title').textContent='DOWN'}
  $('pods').replaceChildren(...Object.values(seen).filter(p=>Date.now()-p.at<10000).map(p=>
    Object.assign(document.createElement('div'),{textContent:p.pod+' · '+p.version+' · up '+p.uptime+'s'})));
  setTimeout(tick,1000);
}
$('crash').onclick=()=>{const k=prompt('Admin key');if(k)fetch('/crash',{method:'POST',headers:{'X-Key':k}})
  .then(r=>{if(!r.ok)alert('Wrong key')})};
tick();
</script>"""

class H(BaseHTTPRequestHandler):
    def send(self, code, body, kind="text/plain"):
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        if self.path == "/api/state": self.send(200, json.dumps(state()), "application/json")
        elif self.path == "/ready": self.send(500 if VER.startswith("bad") else 200, "ready?")
        elif self.path == "/healthz": self.send(200, "ok")
        elif self.path == "/": self.send(200, PAGE, "text/html")
        else: self.send(404, "not found")
    def do_POST(self):
        given = self.headers.get("X-Key", "").encode()
        if self.path != "/crash" or not KEY or not hmac.compare_digest(given, KEY.encode()):
            return self.send(403, "no")
        self.send(200, "crashing")
        threading.Timer(0.2, os._exit, [1]).start()
    def log_message(self, *a): pass

ThreadingHTTPServer(("", 5678), H).serve_forever()
