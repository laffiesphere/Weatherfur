<p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="static/brand/logo-inverted.svg">
    <img alt="Weatherfur" src="static/brand/logo.svg" width="180">
  </picture>
</p>

# Weatherfur

Weather for furry conventions, in suit or out.

You want to know one thing: can I go outside in suit right now? Weatherfur
turns the forecast into one number from 0 to 10, the **Fursuiting Score
(FSI)**, for what you wear: a fullsuit, a partial or no suit.

[weatherfur.org](https://weatherfur.org) ·
[Discord](https://discord.gg/v3QyV8sGsu) ·
[Wiki](https://github.com/laffiesphere/Weatherfur/wiki) ·
[Support the project!](https://ko-fi.com/B0B6BCXY7)

[![Stand With Ukraine](https://raw.githubusercontent.com/vshymanskyy/StandWithUkraine/main/badges/StandWithUkraine.svg)](https://stand-with-ukraine.pp.ua)

![The Weatherfur front page](docs/screenshots/site.webp)

## The event page

Each con gets its own page. At the top is now: what the sky is doing, what
that means for your suit, and the score. Next to it are the con days, laid out
like the timetable in a con book: morning, afternoon, evening and night, each
with the temperature, the chance of rain and the score. Pick no suit, partial
or fullsuit, and every number follows.

On a phone it is one column you scroll down. The last forecast stays on your
phone, so it still works when the con wifi doesn't, and it says how old it is.

![An event page on a desktop and on a phone](docs/screenshots/devices.webp)

Also on the event page:

- **Crystal ball.** The hour-by-hour forecast opens 14 days before the con.
  Before that, the crystal ball shows what those days were like in past
  years, nudged by the ECMWF long-range outlook. It is a hint, not a
  forecast, and it says so.
- **Rain radar** for Europe and the US, with lightning.
- **Model maps**, if you want to see the weather charts yourself.
- **Allergies**: pollen, for the con days.
- **Climate**: how the weather at the venue has changed, and where it is going.
- **Details**: a meteogram, hour by hour, for those who like charts.

English and German, °C or °F, 24 or 12 hours.

## For organisers

**Info kiosk.** A full-screen board for the info desk or the lobby, lying on
its side or standing on its end. A QR code takes people to the event page.
Nothing to click, nothing to log in to.

![The info kiosk in landscape and portrait](docs/screenshots/kiosk.webp)

**Widget.** A weather box for your own website. The builder writes the code
for you to paste.

<img src="docs/screenshots/widget.webp" alt="The widget" width="480">

**Furcasters.** Your own weather volunteers post warnings from their phones.
The warnings show up on the event page, the kiosk and the widget, next to the
official ones.

**WeatherFur API.** Free JSON for your app, bot or stream overlay. No key
needed.

## Getting your con on Weatherfur

It is free, and there are two ways.

1. **On weatherfur.org.** Tell us on [Discord](https://discord.gg/v3QyV8sGsu)
   your event's name, dates, venue, website, logo and roughly how many people
   come. We add it; you install nothing.
2. **Your own copy.** Run Weatherfur yourselves, with your own address,
   colours and admin. Your events can still show up on weatherfur.org.

## Running your own

You need a machine with Docker: a small server, a box at home or a Raspberry
Pi. 1 GB of memory is plenty.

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
password, and add your venue and your event. Everything your instance keeps is
in `data/`, so that is the folder to back up.

The [wiki](https://github.com/laffiesphere/Weatherfur/wiki) has the rest:
setting up, the admin, furcasters, the kiosk, the widget, the API, and how the
score is made.

## Where the weather comes from

From the weather services themselves: DWD (Germany), ECMWF, NOAA,
Météo-France and the Met Office, many of them through
[Open-Meteo](https://open-meteo.com). Every page names the models and runs it
used. All sources and their licences are on the
[attributions page](https://weatherfur.org/attributions).

## Questions, bugs, ideas

Come and say hi on [Discord](https://discord.gg/v3QyV8sGsu).

- Found a bug? [Open an issue](https://github.com/laffiesphere/Weatherfur/issues/new/choose).
- Want to help with the code? Read [CONTRIBUTING.md](CONTRIBUTING.md).
- What is planned: [ROADMAP.md](ROADMAP.md).
- New pictures for this page: `python tools/screenshots.py --base http://localhost:8000 --event <event>`.

[![Star history](https://api.star-history.com/svg?repos=laffiesphere/Weatherfur&type=Date)](https://star-history.com/#laffiesphere/Weatherfur&Date)

## Support the project

Weatherfur is run by volunteers, not for profit. If it helps you, a tip
towards hosting is welcome on [Ko-fi](https://ko-fi.com/B0B6BCXY7).

## Licence

The code is under the [MIT licence](LICENSE). The weather data belongs to its
providers (see the attributions page).

The name "Weatherfur" and its logo are not covered by the licence. You are
welcome to run your own copy under the name; that is what it is for. A public
fork that runs a hub or a service of its own needs its own name, so visitors
know whose site they are on.

AI was used to help build this project.
All art on this site however will remain human art.
