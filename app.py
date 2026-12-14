"""Doomsday Radar: watches Star Cineplex and alerts everyone the moment shows go on sale.

Start it with "Doomsday Radar.bat" (or: pythonw app.py). The app runs at http://127.0.0.1:8765
"""
import ctypes, json, os, random, sys, threading, time, webbrowser
from collections import deque
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import watch

HERE = Path(__file__).resolve().parent
CONFIG_PATH = HERE / "config.json"
ENV_PATH = HERE / ".env"
ENV_KEYS = {"EMAIL_TO": "email_to", "SMTP_USER": "smtp_user", "SMTP_PASS": "smtp_pass", "NTFY_TOPIC": "ntfy_topic"}
PORT = 8765
URL = f"http://127.0.0.1:{PORT}/"
ORIGINS = {f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}"}
DEFAULTS = {"movie_id": watch.DOOMSDAY, "city": "Dhaka", "preferred_venue": "centrepoint-uttara",
            "poll_seconds": 30, "email_to": "", "smtp_user": "", "smtp_pass": "", "ntfy_topic": "",
            "auto_open": True, "alarm": True}


def load_config():
    try:
        saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    return {**DEFAULTS, **{k: v for k, v in saved.items() if k in DEFAULTS and type(v) is type(DEFAULTS[k])}}


def read_env():
    """Settings from Windows environment variables and the .env file (the file wins). Keys are config names."""
    vals = {k: os.environ[k] for k in ENV_KEYS if os.environ.get(k)}
    try:
        vals.update(watch.parse_env(ENV_PATH.read_text(encoding="utf-8-sig"), ENV_KEYS))
    except OSError:
        pass
    return {ENV_KEYS[k]: v for k, v in vals.items()}


def clock():
    return datetime.now().strftime("%H:%M:%S")


class Radar:
    def __init__(self):
        self.lock = threading.Lock()
        self.file_cfg, self.env = load_config(), read_env()  # app settings, .env overrides
        self.cfg = {**self.file_cfg, **self.env}
        self.wake = threading.Event()
        self.alarm_stop = threading.Event()
        self.alarm_stop.set()
        self.venues, self.movies = {}, []
        self.events = deque(maxlen=200)
        self.alerts = []
        self.reset()

    def reset(self):
        self.shows, self.target, self.queue = [], None, None
        self.last_alert, self.seen, self.found_at = None, set(), None
        self.polls, self.last_poll, self.next_poll, self.api_ok, self.last_error = 0, None, None, None, None

    def log(self, msg, level="info"):
        with self.lock:
            self.events.appendleft({"time": clock(), "msg": msg, "level": level})

    def refresh_env(self):
        env = read_env()
        if env != self.env:
            with self.lock:
                self.env = env
                self.cfg = {**self.file_cfg, **env}
            self.log(f"Loaded from .env: {', '.join(sorted(env)) or 'nothing'}.", "ok")

    def movie_title(self):
        return next((m["title"] for m in self.movies if m["id"] == self.cfg["movie_id"]), "Your movie")

    # ---- scanning ----
    def run(self):
        self.log("Radar started. Your PC will stay awake while it runs.")
        if self.env:
            self.log(f"Loaded from .env: {', '.join(sorted(self.env))}.", "ok")
        while True:
            try:
                self.scan()
            except Exception as e:  # never let the scanner thread die
                self.log(f"Unexpected scan problem: {e}", "error")
            with self.lock:
                self.next_poll = time.time() + max(15, self.cfg["poll_seconds"]) + random.uniform(-3, 3)
                wait = self.next_poll - time.time()
            self.wake.wait(max(1, wait))
            self.wake.clear()

    def scan(self):
        self.refresh_env()
        movie_id = self.cfg["movie_id"]
        try:
            if not self.venues:
                venues = {v["id"]: v for v in watch.get("/catalog/api/venues")}
                movies = watch.get(f"/catalog/api/movies?listing=active&orgId={watch.ORG}")
                with self.lock:
                    self.venues = venues
                    self.movies = sorted(({"id": m["id"], "title": (m.get("title") or {}).get("en") or m.get("slug", "?"),
                                           "upcoming": bool(m.get("isUpcoming")),
                                           "release": m.get("localReleaseDate") or m.get("releaseDate")}
                                          for m in movies), key=lambda m: (not m["upcoming"], m["title"]))
                self.log(f"Loaded {len(venues)} branches. Watching {self.movie_title()}.")
            raw = watch.get(f"/inventory/api/shows?movieId={movie_id}")
        except Exception as e:
            with self.lock:
                self.api_ok, self.last_error, self.last_poll = False, str(e), time.time()
                self.polls += 1
            self.log(f"Couldn't reach Star Cineplex: {e}", "error")
            return
        if movie_id != self.cfg["movie_id"]:
            return  # movie changed mid-scan; next scan picks up the new one
        live = watch.live_shows(raw, date.today().isoformat())
        target = watch.pick_target(live, self.venues, self.cfg["city"], self.cfg["preferred_venue"])
        best = target or (min(live, key=lambda s: (s["date"], s["time"])) if live else None)
        queue = None
        if best:
            try:
                queue = watch.get(f"/inventory/api/queue/{best['id']}/active", timeout=8)
            except Exception:
                pass
        new = [s for s in live if s["id"] not in self.seen]
        with self.lock:
            self.seen.update(s["id"] for s in live)
            self.shows, self.target, self.queue = live, best, queue
            self.polls += 1
            self.last_poll, self.api_ok, self.last_error = time.time(), True, None
        for s in new:
            self.log("New show: " + watch.describe(s, self.venues), "found")
        reason = watch.next_alert(self.last_alert, best, target is not None, self.cfg["city"])
        if reason:
            self.last_alert = (best, target is not None)
            self.fire(best, reason)

    # ---- alerts ----
    def fire(self, show, why):
        cfg = dict(self.cfg)
        desc, url, title = watch.describe(show, self.venues), watch.seat_url(show["id"]), self.movie_title()
        alert = {"time": clock(), "kind": "live", "title": f"{title} {why}", "show": desc, "url": url,
                 "emails": None, "push": None}
        with self.lock:
            self.found_at = self.found_at or clock()
            self.alerts.insert(0, alert)
        self.log(f"{title} {why}: {desc}", "found")
        if cfg["auto_open"]:
            webbrowser.open(url)
        if cfg["alarm"]:
            self.start_alarm()
        body = (f"{title} {why}.\n\n{desc}\n\nBook now: {url}\n\n"
                "Once you pick seats they are held for only 2 minutes, so have bKash or your card ready.\n\n"
                "Sent by Doomsday Radar")
        self.deliver_async(alert, cfg, f"{title.upper()} TICKETS ARE LIVE", body)

    def test_alert(self):
        self.refresh_env()
        cfg = dict(self.cfg)
        alert = {"time": clock(), "kind": "test", "title": "Test alert", "show": "", "url": URL,
                 "emails": None, "push": None}
        with self.lock:
            self.alerts.insert(0, alert)
        self.log("Sending a test alert.")
        threading.Thread(target=self.beep_once, daemon=True).start()
        body = ("This is a test from Doomsday Radar.\n\nIf you got this, you'll get an email the moment "
                f"{self.movie_title()} tickets go on sale at Star Cineplex.")
        self.deliver_async(alert, cfg, "Doomsday Radar test alert", body)

    def deliver_async(self, alert, cfg, subject, body):
        def run():
            if cfg["ntfy_topic"]:
                p = watch.push(cfg["ntfy_topic"], subject, alert["show"] or subject, alert["url"])
                with self.lock:
                    alert["push"] = p
                self.log("Phone push sent." if p["ok"] else f"Phone push failed: {p['error']}", "ok" if p["ok"] else "error")
            results = watch.send_emails(watch.parse_emails(cfg["email_to"]), cfg["smtp_user"], cfg["smtp_pass"], subject, body)
            with self.lock:
                alert["emails"] = results
            if results:
                ok = sum(r["ok"] for r in results)
                self.log(f"Emails sent: {ok} of {len(results)}.", "ok" if ok == len(results) else "error")
            else:
                self.log("No email recipients set, so no emails were sent.", "error")
        threading.Thread(target=run, daemon=True).start()

    def start_alarm(self):
        if self.alarm_stop.is_set():
            self.alarm_stop.clear()
            threading.Thread(target=self._alarm, daemon=True).start()

    def _alarm(self):
        try:
            import winsound
        except ImportError:
            return
        while not self.alarm_stop.is_set():
            try:
                winsound.Beep(1500, 350)
                winsound.Beep(1000, 350)
            except RuntimeError:  # no beep device: fall back to the system sound
                winsound.MessageBeep(winsound.MB_ICONHAND)
                time.sleep(1)

    def beep_once(self):
        try:
            import winsound
            winsound.Beep(1500, 250)
            winsound.Beep(1000, 250)
        except Exception:
            pass

    # ---- settings & state ----
    def public_config(self):
        cfg = {k: v for k, v in self.cfg.items() if k != "smtp_pass"}
        cfg["has_pass"] = bool(self.cfg["smtp_pass"])
        cfg["env_keys"] = sorted(self.env)
        return cfg

    def set_config(self, data):
        cfg = dict(self.file_cfg)
        for k, default in DEFAULTS.items():
            if k not in data or k in self.env:  # .env values are edited in the file, never copied into config.json
                continue
            v = data[k]
            if isinstance(default, bool):
                v = bool(v)
            elif isinstance(default, int):
                try:
                    v = min(600, max(15, int(v)))
                except (TypeError, ValueError):
                    raise ValueError("Scan interval must be a number of seconds.")
            else:
                v = str(v or "").strip()
            if k == "smtp_pass" and not v:
                continue  # blank means keep the saved password
            cfg[k] = v
        if not cfg["movie_id"]:
            raise ValueError("Pick a movie to watch.")
        bad = [e for e in watch.parse_emails(cfg["email_to"]) if "@" not in e]
        if bad:
            raise ValueError(f"These aren't email addresses: {', '.join(bad)}")
        CONFIG_PATH.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
        changed_movie = cfg["movie_id"] != self.cfg["movie_id"]
        with self.lock:
            self.file_cfg = cfg
            self.cfg = {**cfg, **self.env}
            if changed_movie:
                self.reset()
        self.log(f"Settings saved. Watching {self.movie_title()}." if changed_movie else "Settings saved.", "ok")
        self.wake.set()
        return self.public_config()

    def state(self):
        with self.lock:
            target_id = self.target["id"] if self.target else None
            return {
                "server_time": time.time(), "cfg": self.public_config(),
                "movie": {"id": self.cfg["movie_id"], "title": self.movie_title()}, "movies": self.movies,
                "venues": [{"id": i, "code": x.get("shortCode", ""), "name": (x.get("name") or {}).get("en", ""),
                            "city": x.get("cityName", ""), "slug": x.get("slug", "")} for i, x in self.venues.items()],
                "shows": [{"id": s["id"], "venueId": s.get("venueId"), "date": s.get("date"), "time": s.get("time"),
                           "format": s.get("format"), "status": s.get("status"), "available": s.get("availableSeats"),
                           "total": s.get("totalSeats"), "url": watch.seat_url(s["id"]), "target": s["id"] == target_id}
                          for s in sorted(self.shows, key=lambda s: (s.get("date", ""), s.get("time", "")))],
                "queue": {k: self.queue.get(k) for k in ("isActive", "opensAt")} if isinstance(self.queue, dict) else None,
                "polls": self.polls, "last_poll": self.last_poll, "next_poll": self.next_poll,
                "api_ok": self.api_ok, "last_error": self.last_error, "found_at": self.found_at,
                "alarm_on": not self.alarm_stop.is_set(), "events": list(self.events)[:60],
                "alerts": [dict(a) for a in self.alerts[:20]],
            }


radar = Radar()
server = None


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, obj, code=200):
        self.send(code, json.dumps(obj).encode("utf-8"), "application/json")

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self.send(200, (HERE / "ui.html").read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/api/state":
            self.send_json(radar.state())
        else:
            self.send_json({"error": "Not found"}, 404)

    def do_POST(self):
        if self.headers.get("Origin") not in (None, *ORIGINS):  # block other websites from driving the app
            return self.send_json({"error": "Forbidden"}, 403)
        try:
            data = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        except ValueError:
            return self.send_json({"error": "Bad request"}, 400)
        if self.path == "/api/config":
            try:
                self.send_json(radar.set_config(data if isinstance(data, dict) else {}))
            except ValueError as e:
                self.send_json({"error": str(e)}, 400)
        elif self.path == "/api/test-alert":
            radar.test_alert()
            self.send_json({"ok": True})
        elif self.path == "/api/stop-alarm":
            radar.alarm_stop.set()
            radar.log("Alarm stopped.")
            self.send_json({"ok": True})
        elif self.path == "/api/scan-now":
            radar.wake.set()
            self.send_json({"ok": True})
        elif self.path == "/api/quit":
            self.send_json({"ok": True})
            radar.alarm_stop.set()
            threading.Thread(target=server.shutdown, daemon=True).start()
        else:
            self.send_json({"error": "Not found"}, 404)


class Server(ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"  # on Windows reuse would let a 2nd copy bind the same port
    daemon_threads = True


def main():
    global server
    try:
        server = Server(("127.0.0.1", PORT), Handler)
    except OSError:  # already running: just show it
        webbrowser.open(URL)
        return
    try:  # keep the PC from sleeping while the radar runs (ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)
    except Exception:
        pass
    threading.Thread(target=radar.run, daemon=True).start()
    if "--no-browser" not in sys.argv:
        webbrowser.open(URL)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        radar.alarm_stop.set()


if __name__ == "__main__":
    main()
