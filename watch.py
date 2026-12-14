"""Star Cineplex API helpers and alert senders, used by app.py."""
import json, re, smtplib, urllib.request
from datetime import datetime
from email.message import EmailMessage

API = "https://api.kichole.com"
ORG = "0ab00001-0000-0000-0000-000000000001"  # Star Cineplex
DOOMSDAY = "644a3bb9-0dca-4b45-87b4-f86c90936dc5"  # Avengers: Doomsday


def get(path, timeout=15):
    req = urllib.request.Request(API + path, headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def live_shows(shows, today):
    return [s for s in shows if s.get("status") != "Cancelled" and s.get("date", "") >= today]


def pick_target(shows, venues, city="Dhaka", preferred="centrepoint-uttara"):
    """First day first show in `city`, preferring `preferred` branch on a tie; None if no show there yet."""
    in_city = [s for s in shows if not city or venues.get(s["venueId"], {}).get("cityName") == city]
    if not in_city:
        return None
    first_day = min(s["date"] for s in in_city)
    day = sorted((s for s in in_city if s["date"] == first_day), key=lambda s: s["time"])
    pref = [s for s in day if venues.get(s["venueId"], {}).get("slug") == preferred]
    return pref[0] if pref and pref[0]["time"] == day[0]["time"] else day[0]


def next_alert(last, best, best_in_city, city="Dhaka"):
    """Reason to alert now, or None. `last` is (show, in_city) from the previous alert, or None.
    Re-alerts only on a real improvement, so it can't spam: now on sale, first show in city, or an earlier show."""
    if not best:
        return None
    if last is None:
        return "is on sale" if best.get("status") == "Selling" else f"is listed ({best.get('status')}), not on sale yet"
    prev, prev_in_city = last
    if best.get("status") == "Selling" and prev.get("status") != "Selling":
        return "is now on sale"
    if best_in_city and not prev_in_city:
        return f"now has a show in {city}"
    if best_in_city == prev_in_city and (best["date"], best["time"]) < (prev["date"], prev["time"]):
        return "has an earlier show"
    return None


def describe(s, venues):
    name = (venues.get(s.get("venueId"), {}).get("name") or {}).get("en") or "Unknown branch"
    try:
        when = datetime.strptime(f'{s["date"]} {s["time"]}', "%Y-%m-%d %H:%M").strftime("%a %d %b, %I:%M %p")
    except (KeyError, ValueError):
        when = f'{s.get("date")} {s.get("time")}'
    return f'{when}, {s.get("format", "")} at {name} ({s.get("status")})'


def seat_url(show_id):
    return f"https://starcineplex.com/shows/{show_id}/seats"


def parse_emails(text):
    return [e for e in re.split(r"[,;\s]+", text or "") if e]


def parse_env(text, keys):
    """KEY=value lines (.env format) -> {KEY: value} for the given keys; skips comments and blank values."""
    out = {}
    for line in text.splitlines():
        k, sep, v = line.partition("=")
        k = k.strip().removeprefix("export ").strip()
        v = v.strip().strip('"').strip("'")
        if sep and k in keys and v and not line.lstrip().startswith("#"):
            out[k] = v
    return out


def send_emails(to_list, user, password, subject, body, host="smtp.gmail.com"):
    """One email per recipient so each gets its own status. Never raises; returns [{to, ok, error}]."""
    if not to_list:
        return []
    if not (user and password):
        return [{"to": t, "ok": False, "error": "Sender Gmail or app password is not set"} for t in to_list]
    results = []
    try:
        with smtplib.SMTP_SSL(host, 465, timeout=20) as s:
            s.login(user, password.replace(" ", ""))
            for t in to_list:
                if "@" not in t:
                    results.append({"to": t, "ok": False, "error": "Not an email address"})
                    continue
                m = EmailMessage()
                m["Subject"], m["From"], m["To"] = subject, user, t
                m.set_content(body)
                try:
                    s.send_message(m)
                    results.append({"to": t, "ok": True, "error": None})
                except Exception as e:
                    results.append({"to": t, "ok": False, "error": str(e)})
    except smtplib.SMTPAuthenticationError:
        err = "Gmail rejected the sender login. Use a Gmail app password, not your normal password."
        results += [{"to": t, "ok": False, "error": err} for t in to_list if t not in {r["to"] for r in results}]
    except Exception as e:
        results += [{"to": t, "ok": False, "error": str(e)} for t in to_list if t not in {r["to"] for r in results}]
    return results


def push(topic, title, msg, url):
    """ntfy.sh phone push. Never raises; returns {ok, error}."""
    try:
        req = urllib.request.Request(f"https://ntfy.sh/{topic}", data=msg.encode("utf-8"), headers={
            "Title": title.encode("latin-1", "replace").decode("latin-1"), "Priority": "urgent", "Click": url})
        urllib.request.urlopen(req, timeout=10).close()
        return {"ok": True, "error": None}
    except Exception as e:
        return {"ok": False, "error": str(e)}
