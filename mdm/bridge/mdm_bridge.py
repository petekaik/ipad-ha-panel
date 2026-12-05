#!/usr/bin/env python3
"""mdm-bridge: NanoMDM webhook -> Home Assistant, plus a small bounded command API for HA/Mona.

Stdlib only. Runs next to NanoMDM (docker network `mdm`), reached by HA through Caddy at /bridge/.
- POST /webhook                 NanoMDM events (check-ins, command results). Internal network only.
- POST /bridge/refresh          queue DeviceInformation for every iPad (max once per 5 min)
- POST /bridge/restart/<slug>   queue RestartDevice for one known iPad (max once per 2 h per iPad)
- GET  /bridge/status           JSON of what the bridge knows
/bridge/* needs `Authorization: Bearer $BRIDGE_TOKEN`.
Every 30 min it asks each enrolled iPad for DeviceInformation. Results go to HA's webhook as JSON;
HA's trigger-based template sensors (ha/packages/house_ipad_mdm.yaml) keep them across restarts.
Not offered on purpose: erase, lock, passcode, profiles, lost mode (notes in the private home repo).
"""
import base64
import json
import os
import plistlib
import re
import threading
import time
import urllib.request
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

NANOMDM_URL = os.environ.get("NANOMDM_URL", "http://nanomdm:9000")
NANOMDM_API_KEY = os.environ["NANOMDM_API_KEY"]
HA_WEBHOOK_URL = os.environ["HA_WEBHOOK_URL"]          # http://homeassistant.local:8123/api/webhook/<id>
BRIDGE_TOKEN = os.environ["BRIDGE_TOKEN"]
STATE_FILE = os.environ.get("STATE_FILE", "/data/state.json")
POLL_S = int(os.environ.get("POLL_SECONDS", "1800"))
# Optional fixed names: "SERIAL=ylakerta,SERIAL2=alakerta" (after an erase the iPad is just called "iPad").
SERIAL_SLUGS = dict(p.split("=", 1) for p in os.environ.get("IPAD_SERIALS", "").split(",") if "=" in p)
RESTART_MIN_S = 2 * 3600
REFRESH_MIN_S = 300
QUERIES = ["BatteryLevel", "DeviceName", "OSVersion", "BuildVersion", "ModelName", "SerialNumber",
           "WiFiMAC", "AvailableDeviceCapacity", "DeviceCapacity", "IsSupervised"]

lock = threading.Lock()


def log(*a):
    print(datetime.now().strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)


def load():
    try:
        with open(STATE_FILE) as f:
            return json.load(f)
    except FileNotFoundError:
        return {"devices": {}, "last_refresh": 0}


state = load()


def save():
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, indent=1, sort_keys=True)
    os.replace(tmp, STATE_FILE)


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def slugify(name):
    s = name.lower().replace("ä", "a").replace("ö", "o").replace("å", "a")
    s = re.sub(r"^ipad\s*", "", s)
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_") or "ipad"


def slug_for(dev):
    info = dev.get("info", {})
    return SERIAL_SLUGS.get(info.get("SerialNumber", "")) or slugify(info.get("DeviceName", "iPad"))


def http(method, url, body=None, headers=None, timeout=15):
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read()


def enqueue(udid, request_type, extra=None):
    cmd = {"RequestType": request_type}
    cmd.update(extra or {})
    body = plistlib.dumps({"Command": cmd, "CommandUUID": str(uuid.uuid4()).upper()})
    auth = base64.b64encode(f"nanomdm:{NANOMDM_API_KEY}".encode()).decode()
    status, out = http("PUT", f"{NANOMDM_URL}/v1/enqueue/{udid}", body,
                       {"Authorization": f"Basic {auth}", "Content-Type": "application/x-apple-aspen-mdm"})
    log("enqueue", request_type, udid[:8], status, out[:200])
    return status


def to_ha(dev, event):
    info = dev.get("info", {})
    bl = info.get("BatteryLevel")
    payload = {
        "slug": slug_for(dev),
        "event": event,
        "name": info.get("DeviceName"),
        "battery": round(bl * 100) if isinstance(bl, (int, float)) and bl >= 0 else None,
        "os": info.get("OSVersion"),
        "build": info.get("BuildVersion"),
        "model": info.get("ModelName"),
        "supervised": info.get("IsSupervised"),
        "free_gb": round(info["AvailableDeviceCapacity"], 1) if "AvailableDeviceCapacity" in info else None,
        "last_checkin": dev.get("last_seen"),
        "last_info": dev.get("last_info"),
        "last_restart": dev.get("last_restart"),
    }
    try:
        http("POST", HA_WEBHOOK_URL, json.dumps(payload).encode(), {"Content-Type": "application/json"}, timeout=10)
    except Exception as e:  # HA down: the next poll sends it again
        log("ha webhook failed", e)


def handle_webhook(ev):
    topic = ev.get("topic", "")
    body = ev.get("acknowledge_event") or ev.get("checkin_event") or {}
    udid = body.get("udid") or body.get("enrollment_id")
    if not udid:
        return
    try:
        raw = plistlib.loads(base64.b64decode(body.get("raw_payload", "")))
    except Exception:
        raw = {}
    with lock:
        devs = state["devices"]
        if topic == "mdm.CheckOut":
            devs.pop(udid, None)
            save()
            log("checkout", udid[:8])
            return
        dev = devs.setdefault(udid, {"info": {}})
        dev["last_seen"] = now_iso()
        new = False
        if topic == "mdm.TokenUpdate" and not dev.get("enrolled"):
            dev["enrolled"] = now_iso()
            new = True
        if isinstance(raw.get("QueryResponses"), dict):
            dev["info"].update({k: v for k, v in raw["QueryResponses"].items() if isinstance(v, (str, int, float, bool))})
            dev["last_info"] = now_iso()
        save()
        snapshot = json.loads(json.dumps(dev))
    if new:
        log("enrolled", udid[:8])
        threading.Thread(target=enqueue, args=(udid, "DeviceInformation", {"Queries": QUERIES}), daemon=True).start()
    if snapshot["info"].get("DeviceName") or snapshot["info"].get("SerialNumber"):  # name known: HA can file it
        to_ha(snapshot, "info" if "QueryResponses" in raw else topic)


def refresh_all():
    with lock:
        udids = list(state["devices"])
        state["last_refresh"] = time.time()
        save()
    for u in udids:
        try:
            enqueue(u, "DeviceInformation", {"Queries": QUERIES})
        except Exception as e:
            log("refresh failed", u[:8], e)


def poller():
    while True:
        time.sleep(POLL_S)
        refresh_all()


class H(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _authed(self):
        return self.headers.get("Authorization", "") == f"Bearer {BRIDGE_TOKEN}"

    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path == "/bridge/status" and self._authed():
            with lock:
                out = {slug_for(d): {k: d.get(k) for k in ("last_seen", "last_info", "last_restart", "enrolled")}
                       | {"info": d.get("info")} for d in state["devices"].values()}
            return self._send(200, out)
        self._send(404, {"error": "not found"})

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        data = self.rfile.read(n) if n else b""
        if self.path == "/webhook":
            # Only NanoMDM on the internal network reaches this: Caddy does not route /webhook.
            try:
                handle_webhook(json.loads(data))
            except Exception as e:
                log("webhook error", e)
            return self._send(200, {"ok": True})
        if not self.path.startswith("/bridge/") or not self._authed():
            return self._send(404, {"error": "not found"})
        if self.path == "/bridge/refresh":
            if time.time() - state.get("last_refresh", 0) < REFRESH_MIN_S:
                return self._send(429, {"error": "refreshed less than 5 min ago"})
            threading.Thread(target=refresh_all, daemon=True).start()
            return self._send(202, {"ok": True})
        m = re.fullmatch(r"/bridge/restart/([a-z0-9_]+)", self.path)
        if m:
            slug = m.group(1)
            with lock:
                hits = [(u, d) for u, d in state["devices"].items() if slug_for(d) == slug]
                if len(hits) != 1:
                    return self._send(404, {"error": f"no single iPad called {slug}"})
                udid, dev = hits[0]
                last = dev.get("last_restart_ts", 0)
                if time.time() - last < RESTART_MIN_S:
                    return self._send(429, {"error": "restarted less than 2 h ago", "last_restart": dev.get("last_restart")})
                dev["last_restart_ts"] = time.time()
                dev["last_restart"] = now_iso()
                save()
            status = enqueue(udid, "RestartDevice")
            log("restart requested", slug)
            return self._send(202 if status < 300 else 502, {"ok": status < 300, "slug": slug})
        self._send(404, {"error": "not found"})


if __name__ == "__main__":
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    threading.Thread(target=poller, daemon=True).start()
    log("mdm-bridge listening on :8080,", len(state["devices"]), "devices known")
    ThreadingHTTPServer(("0.0.0.0", 8080), H).serve_forever()
