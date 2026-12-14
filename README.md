# Doomsday Radar

Doomsday Radar is a small desktop app that watches [Star Cineplex](https://starcineplex.com) (Bangladesh) for a movie's showtimes. When the first show goes on sale, it wakes you up: it opens the seat page, rings an alarm on your PC, and emails and notifies everyone on your list.

It was built for the *Avengers: Doomsday* opening, but it can watch any movie that Star Cineplex lists.

![Doomsday Radar showing three branches with shows](docs/screenshot.png)

## What it does

- **Watches around the clock.** It checks Star Cineplex every 30 seconds while your PC is on.
- **Shows a radar.** All 9 branches appear on a radar scope at their real direction and distance from Dhaka. A branch lights up and gets a label the moment it lists shows.
- **Picks the show you want.** By default that's the first show on the first day in your city, preferring your favourite branch if it has the same earliest slot.
- **Alerts everyone at once.** When shows appear:
  - It opens the seat page in your browser.
  - It rings an alarm on the PC until you stop it.
  - It emails everyone on your list.
  - It sends a phone notification through the free [ntfy](https://ntfy.sh) app.
- **Alerts again when it matters**, and never more than that:
  - a show changes from listed to on sale
  - the first show appears in your city
  - an earlier show appears
- **Shows delivery status.** You can see whether each person's email was sent, and why one failed.
- **Runs quietly.** It keeps the PC from sleeping while it runs. Opening it twice just shows the window that's already open.

It **does not** log in, hold seats or pay for you. You book in your own browser. Star Cineplex holds seats for only 2 minutes once you choose them, so have bKash or your card ready.

## Requirements

- Windows 10 or 11
- [Python](https://www.python.org/downloads/) 3.10 or newer. Nothing else to install: it only uses Python's standard library.

It's built and tested on Windows. On macOS or Linux, `python3 app.py` should run, but without the alarm and the keep-awake feature. That's untested.

## Get started

1. Download the repository, or clone it:
   ```
   git clone https://github.com/HippomasAKiB1/cine-ticket.git
   ```
2. Double-click **`Doomsday Radar.bat`**. The app opens in your browser at http://127.0.0.1:8765.
3. Open **Settings**. Choose the movie, your city and your preferred branch, then add who to alert (see below).
4. Press **Send test alert** and check that everyone received it. Look in spam too.

For one-click starts, make a desktop shortcut to `Doomsday Radar.bat`. To have it start when you sign in, put the shortcut in your Startup folder (press `Win + R` and type `shell:startup`).

## Set up alerts

### Email (Gmail)

Alerts are sent from a Gmail account using an **app password**. Gmail won't accept your normal password here.

1. Turn on [2-Step Verification](https://myaccount.google.com/signinoptions/twosv) for the sending account.
2. Create an app password at [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords).
3. Enter it in the app's Settings, or in a `.env` file (next section).

If the app password page says *"The setting you are looking for is not available"*, 2-Step Verification is off. Work and school accounts may not allow app passwords at all, so use a personal Gmail as the sender.

### Phone notifications (ntfy)

1. Everyone installs the free **ntfy** app ([Android](https://play.google.com/store/apps/details?id=io.heckel.ntfy) / [iOS](https://apps.apple.com/app/ntfy/id1625396347)).
2. Everyone subscribes to the same hard-to-guess topic, for example `doomsday-yourname-x7k2`.
3. Put that topic in Settings or in `.env`.

ntfy is free and needs no account. Anyone who knows the topic name can read the alerts, so don't use an obvious one.

### Using a `.env` file instead of Settings

Copy `.env.example` to `.env` and fill it in:

```
EMAIL_TO=friend1@gmail.com, friend2@gmail.com
SMTP_USER=sender@gmail.com
SMTP_PASS=abcd efgh ijkl mnop
NTFY_TOPIC=doomsday-yourname-x7k2
```

Values in `.env` override the Settings screen, and those fields show as locked there. The app re-reads the file on every scan, so there's no need to restart it. Windows environment variables with the same names work too.

`.env` and `config.json` (where Settings are saved) are git-ignored, because they hold your password.

## Settings

| Setting | Default | Notes |
|---|---|---|
| Movie | Avengers: Doomsday | Any movie Star Cineplex lists, including coming-soon titles |
| City | Dhaka | The best pick comes from this city |
| Preferred branch | Centrepoint, Uttara | Wins a tie for the earliest show |
| Check every | 30 seconds | 15 to 600. Please keep it gentle. |
| Open seat page automatically | On | Opens in your default browser |
| Ring a loud alarm | On | Rings until you press **Stop alarm** |

If Windows has animations turned off, the radar starts paused. Click **Sweep: On** under the radar to animate it.

## How it works

- `app.py` is a small local web server (`127.0.0.1:8765`) with a background scanner.
- Each scan reads Star Cineplex's public showtime data for the chosen movie:
  - Every show that isn't cancelled counts as a find.
  - Alerts follow the rules in `watch.py`.
- `ui.html` is the whole interface: the radar is drawn on a canvas, and the page updates every second.

```
app.py          local server, scanner, alerts, settings
watch.py        Star Cineplex API helpers, show picking, email and ntfy senders
ui.html         the interface and radar
test_watch.py   tests (run: python test_watch.py)
docs/           research notes on the Star Cineplex site, and the screenshot
```

Research notes on how the site and its API work are in [docs/research.md](docs/research.md).

## Responsible use

- This is an unofficial, personal tool. It is not affiliated with or endorsed by Star Cineplex.
- It only reads public showtime information, like a browser does. It doesn't log in, hold seats, buy tickets, or get around Cloudflare or the site's waiting room.
- Keep the check interval reasonable. The app won't go below 15 seconds.
- Use it to buy tickets for yourself and your friends, not to resell them.

## License

[MIT](LICENSE)
