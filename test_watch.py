from watch import live_shows, next_alert, parse_emails, parse_env, pick_target, send_emails

V = {
    "cp": {"slug": "centrepoint-uttara", "cityName": "Dhaka"},
    "bsc": {"slug": "bashundhara-city", "cityName": "Dhaka"},
    "ctg": {"slug": "bali-arcade", "cityName": "Chittagong"},
}
def show(i, venue, d, t, status="Selling"):
    return {"id": i, "venueId": venue, "date": d, "time": t, "status": status}

# Cancelled and past shows are ignored
assert live_shows([show(1, "cp", "2026-12-18", "10:00", "Cancelled"), show(2, "cp", "2026-10-01", "10:00")], "2026-12-15") == []
# Earliest Dhaka show on first day wins over a later Centrepoint show; Chattogram ignored even if earlier
assert pick_target([show(1, "cp", "2026-12-18", "12:00"), show(2, "bsc", "2026-12-18", "09:00"), show(3, "ctg", "2026-12-18", "08:00")], V)["id"] == 2
# Centrepoint wins a tie on the earliest slot
assert pick_target([show(1, "bsc", "2026-12-18", "09:00"), show(2, "cp", "2026-12-18", "09:00")], V)["id"] == 2
# First day beats later days
assert pick_target([show(1, "cp", "2026-12-19", "08:00"), show(2, "bsc", "2026-12-18", "23:00")], V)["id"] == 2
# No Dhaka show -> None
assert pick_target([show(1, "ctg", "2026-12-18", "08:00")], V) is None
# Preferred branch "" (no preference) -> earliest city show
assert pick_target([show(1, "cp", "2026-12-18", "10:00"), show(2, "bsc", "2026-12-18", "09:00")], V, "Dhaka", "")["id"] == 2

# Re-alert rules
s9 = show(1, "cp", "2026-12-18", "09:00", "Scheduled")
assert next_alert(None, None, False) is None
assert next_alert(None, s9, True).startswith("is listed")
assert next_alert((s9, True), show(1, "cp", "2026-12-18", "09:00"), True) == "is now on sale"
sell = show(1, "bsc", "2026-12-18", "12:00")
assert next_alert((sell, True), sell, True) is None  # same show again: no spam
assert next_alert((sell, True), show(2, "cp", "2026-12-18", "09:00"), True) == "has an earlier show"
assert next_alert((sell, True), show(2, "cp", "2026-12-19", "09:00"), True) is None  # later day: no alert
assert next_alert((show(3, "ctg", "2026-12-18", "08:00"), False), sell, True) == "now has a show in Dhaka"

assert parse_emails("a@x.com, b@y.com;c@z.com\n\n d@w.com ") == ["a@x.com", "b@y.com", "c@z.com", "d@w.com"]
assert parse_emails("a@x.com b@y.com") == ["a@x.com", "b@y.com"]
K = {"SMTP_USER", "SMTP_PASS", "EMAIL_TO"}
env = parse_env('# comment\nSMTP_USER = me@gmail.com\nSMTP_PASS="abcd efgh ijkl mnop"\nexport EMAIL_TO=a@x.com,b@y.com\n'
                'EMPTY=\nNTFY_TOPIC=ignored-not-in-keys\n#SMTP_USER=old@gmail.com\nSMTP_PASS_X=nope', K)
assert env == {"SMTP_USER": "me@gmail.com", "SMTP_PASS": "abcd efgh ijkl mnop", "EMAIL_TO": "a@x.com,b@y.com"}, env
assert parse_env("SMTP_USER=", K) == {}  # blank value means "not set"
assert send_emails([], "u", "p", "s", "b") == []
# Missing sender credentials -> per-recipient failure, no exception
r = send_emails(["a@x.com", "b@y.com"], "", "", "s", "b")
assert [x["ok"] for x in r] == [False, False] and all(x["error"] for x in r)
print("ok")
