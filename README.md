# Weatherfur

**Weather for furry conventions and events, in suit or out.**

Weatherfur answers one question: *can I go outside in suit right now?* It
turns the forecast into one score from 0 to 10, the **Fursuiting Index**, for
whatever you wear: a full suit, a partial, or no suit at all.

<p>
  <a href="https://discord.gg/v3QyV8sGsu"><img alt="Join us on Discord" src="https://img.shields.io/badge/Discord-Join%20us-5865F2?style=for-the-badge&logo=discord&logoColor=white"></a>
  <a href="https://weatherfur.org"><img alt="weatherfur.org" src="https://img.shields.io/badge/Try%20it-weatherfur.org-2563eb?style=for-the-badge"></a>
  <a href="https://ko-fi.com/B0B6BCXY7"><img alt="Support on Ko-fi" src="https://img.shields.io/badge/Ko--fi-Support-FF5E5B?style=for-the-badge&logo=kofi&logoColor=white"></a>
</p>

<p>
  <a href="https://github.com/laffiesphere/Weatherfur/stargazers"><img alt="Stars" src="https://img.shields.io/github/stars/laffiesphere/Weatherfur?style=flat-square"></a>
  <a href="https://github.com/laffiesphere/Weatherfur/network/members"><img alt="Forks" src="https://img.shields.io/github/forks/laffiesphere/Weatherfur?style=flat-square"></a>
  <a href="https://github.com/laffiesphere/Weatherfur/issues"><img alt="Open issues" src="https://img.shields.io/github/issues/laffiesphere/Weatherfur?style=flat-square"></a>
  <a href="https://github.com/laffiesphere/Weatherfur/commits/main"><img alt="Last commit" src="https://img.shields.io/github/last-commit/laffiesphere/Weatherfur?style=flat-square"></a>
  <a href="https://github.com/laffiesphere/Weatherfur/graphs/commit-activity"><img alt="Commits per month" src="https://img.shields.io/github/commit-activity/m/laffiesphere/Weatherfur?style=flat-square"></a>
  <a href="https://github.com/laffiesphere/Weatherfur/graphs/contributors"><img alt="Contributors" src="https://img.shields.io/github/contributors/laffiesphere/Weatherfur?style=flat-square"></a>
  <img alt="Code size" src="https://img.shields.io/github/languages/code-size/laffiesphere/Weatherfur?style=flat-square">
  <a href="LICENSE"><img alt="Licence" src="https://img.shields.io/github/license/laffiesphere/Weatherfur?style=flat-square"></a>
</p>

[![Stand With Ukraine](https://raw.githubusercontent.com/vshymanskyy/StandWithUkraine/main/badges/StandWithUkraine.svg)](https://stand-with-ukraine.pp.ua)

![The Weatherfur front page](docs/screenshots/site.webp)

---

## What you get

**A page for every event.** The score for right now, the next 24 hours and
every day of the con, with an arrival and a departure day. Pick what you wear,
and every number follows. A short packing list tells you what to bring.

**Works on your phone**, and keeps working on a crowded con network: the last
forecast stays on your phone and says how old it is.

![An event page on a desktop and on a phone](docs/screenshots/devices.webp)

**A crystal ball for later.** The hourly forecast opens 14 days before the
event. Before that, the crystal ball shows what those days were usually like
in past years, nudged by the long-range outlook from ECMWF. It is a hint, not
a forecast, and it says so.

**For organisers**

- **Info kiosk**: a full-screen board for the info desk or the lobby, with a
  QR code to the event's page. Nothing to click, nothing to log in to.
- **Widget**: a weather box for your own website. The builder writes the code
  to paste.
- **WeatherFur API**: free JSON for your app, bot or stream overlay. No key
  needed.
- **Furcasters**: your own weather volunteers post warnings from their
  phones. Their warnings show up on the event page, the kiosk and the widget.
- Official warnings, rain radar (Europe and the US), model maps and pollen.
- English and German, °C/°F, 24 or 12 hours.

The info kiosk, on a screen lying on its side or standing on its end:

![The info kiosk in landscape and portrait](docs/screenshots/kiosk.webp)

The widget, as it sits on your own website:

<img src="docs/screenshots/widget.webp" alt="The widget" width="480">

## Get your event on Weatherfur

It is free. There are two ways:

1. **On weatherfur.org.** Send us your event's name, dates, venue, website,
   logo and roughly how many people come, on our
   [Discord](https://discord.gg/v3QyV8sGsu). We add it, and you have nothing
   to install.
2. **Your own copy.** Run Weatherfur yourselves, with your own address,
   colours and admin. Your events can still show up on weatherfur.org.

## Run your own

You need a machine with Docker (a small server, a box at home or a Raspberry
Pi; 1 GB of memory is plenty).

```bash
# 1. Build the image (a ready-made one comes with the first release)
git clone https://github.com/laffiesphere/Weatherfur.git
docker build -t ghcr.io/laffiesphere/weatherfur:latest Weatherfur

# 2. Make your instance's folder
mkdir weatherfur && cd weatherfur && mkdir data
cp ../Weatherfur/compose.example.yml compose.yml
docker compose run --rm weatherfur python -m app.cli init    # puts the starter files in data/

# 3. Start it
docker compose up -d
```

Then open `http://<your server>:8000/admin` from the same network, set your
password, and add your venue and your event. Everything your instance keeps
is in `data/`, so that is the folder to back up.

The full instructions are in the **[wiki](https://github.com/laffiesphere/Weatherfur/wiki)**:
setting up, the admin, the furcasters, the kiosk, the widget, the API, and how
the score is made.

## Where the weather comes from

Forecasts from the weather services themselves: DWD (Germany), ECMWF, NOAA,
Météo-France and the Met Office, many of them through
[Open-Meteo](https://open-meteo.com). Every page names the models and runs it
used. The full list of sources and their licences is on the site's
[attributions page](https://weatherfur.org/attributions).

## Help and ideas

Questions, ideas and feedback are welcome on our Discord:

<a href="https://discord.gg/v3QyV8sGsu"><img alt="Join us on Discord" src="https://img.shields.io/badge/Discord-Join%20us-5865F2?style=for-the-badge&logo=discord&logoColor=white"></a>

- Found a bug? [Open an issue](https://github.com/laffiesphere/Weatherfur/issues/new/choose).
- Want to help with code? Read [CONTRIBUTING.md](CONTRIBUTING.md).
- What is planned: [ROADMAP.md](ROADMAP.md).
- New pictures for this page: `python tools/screenshots.py --base http://localhost:8000 --event <event>`.

## The project in numbers

[![Star history](https://api.star-history.com/svg?repos=laffiesphere/Weatherfur&type=Date)](https://star-history.com/#laffiesphere/Weatherfur&Date)

## Support the project

Weatherfur is a volunteer project and is not run for profit. If it helps you,
a tip towards hosting is appreciated:

[![ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/B0B6BCXY7)

## Licence

The code is under the [MIT licence](LICENSE). Weather data belongs to its
providers (see the attributions page).

The name "Weatherfur" and its logo are not covered by the licence. You are
welcome to run your own copy under the name; that is what it is for. A public
fork that runs a hub or a service of its own needs its own name, so visitors
know whose site they are on.

AI was used to help build this project.
All art on this site however will remain human art.