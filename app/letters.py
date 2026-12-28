"""What the site's emails say and look like (2026-12-28).

Two letters, both to a con that asked to be listed (app/applications.py): the
way back to its request, and that its event is online, with the way to change
it from then on.

**The look** is the site by day: its sky, one light card, the drawn logo, and
blue only for the button. Tables and inline styles, because that is what mail
programs understand; 560 px wide at most, one column, so a phone needs nothing
of its own. The logo travels inside the email. Nothing is loaded from
anywhere, so opening it tells nobody anything.

**The words** go to an address someone typed into a public form, perhaps a
stranger's. So the letter carries none of the applicant's own text but the
name, and that only if no mail program could make a link of it: this must not
become a way to send people one's advertising in Weatherfur's name.
"""

from __future__ import annotations

import re
from datetime import date
from functools import lru_cache
from html import escape
from pathlib import Path
from typing import Any, Dict, List, Tuple

from app.config import settings

LOGO = Path(__file__).resolve().parent.parent / "static" / "brand" / "mail-logo.png"

SKY = "#b3cdec"
CARD = "#f4f8fd"
INK = "#0f1720"
TEXT = "#2a3340"
MUTED = "#4f5b6a"
BLUE = "#2f6fdb"
RULE = "#c9d9ea"
FONT = "Signika,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"

#: What a mail program might turn into a link, a phone number or a mention.
LINKISH = re.compile(r"[@/\\<>\[\]]|\w\.\w|www|https?|\d{6,}", re.I)

MONTHS = {
    "en": ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"),
    "de": ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"),
}

WORDS = {
    "en": {
        "subject": "Your request for {name}",
        "subject_plain": "Your request",
        "peek": "Change the details or see our answer on your request's own page.",
        "title": "We have your request",
        "lead": "Thank you for wanting {name} on {site}. We read every request ourselves. Our answer will be on your request's page.",
        "event": "your event",
        "button": "Open your request",
        "can": "There you can change the details, show us that the website is yours, or take the request back. This works until we decide.",
        "keep": "Whoever has this link can change the request, so share it only with your team.",
        "reply": "Questions? Just reply to this email.",
        "why": "You get this because someone entered this address at {host}. If that was not you, you can ignore it: nothing goes online without our check, and we delete the address once we decide, or after {days} days at the latest.",
        "imprint": "Impressum",
        "on_subject": "{name} is online",
        "on_subject_plain": "Your event is online",
        "on_peek": "Your event has its page. Here is the link to change it later.",
        "on_title": "Your event is online",
        "on_lead": "{name} now has its own page on {site}, with the weather for your venue.",
        "on_event": "Your event",
        "on_button": "See your page",
        "on_can": "Did the dates, the venue or the website change? Tell us with this link:",
        "on_link": "Change your event",
        "on_after": "We check every change before it goes online. The link works until your event is over.",
        "on_keep": "Keep this email, and share the link only with your team.",
        "on_why": "You get this because this address was entered with the request at {host}. It is now deleted from our site, so this is our last email about it.",
    },
    "de": {
        "subject": "Deine Anfrage für {name}",
        "subject_plain": "Deine Anfrage",
        "peek": "Angaben ändern oder unsere Antwort sehen: auf der Seite deiner Anfrage.",
        "title": "Deine Anfrage ist da",
        "lead": "Danke, dass du {name} auf {site} haben möchtest. Wir lesen jede Anfrage selbst. Unsere Antwort steht dann auf der Seite deiner Anfrage.",
        "event": "dein Event",
        "button": "Anfrage öffnen",
        "can": "Dort kannst du die Angaben ändern, uns zeigen, dass die Website euch gehört, oder die Anfrage zurückziehen. Das geht, bis wir entschieden haben.",
        "keep": "Wer diesen Link hat, kann die Anfrage ändern. Gib ihn also nur an dein Team weiter.",
        "reply": "Fragen? Antworte einfach auf diese Mail.",
        "why": "Du bekommst das, weil jemand diese Adresse auf {host} eingetragen hat. Warst du das nicht, kannst du die E-Mail ignorieren: Ohne unsere Prüfung geht nichts online, und wir löschen die Adresse, sobald wir entschieden haben, spätestens nach {days} Tagen.",
        "imprint": "Impressum",
        "on_subject": "{name} ist online",
        "on_subject_plain": "Dein Event ist online",
        "on_peek": "Dein Event hat seine Seite. Hier ist der Link, um es später zu ändern.",
        "on_title": "Dein Event ist online",
        "on_lead": "{name} hat jetzt eine eigene Seite auf {site}, mit dem Wetter für euren Veranstaltungsort.",
        "on_event": "Dein Event",
        "on_button": "Zur Seite",
        "on_can": "Haben sich die Tage, der Ort oder die Website geändert? Sag es uns über diesen Link:",
        "on_link": "Event ändern",
        "on_after": "Wir sehen uns jede Änderung an, bevor sie online geht. Der Link gilt, bis euer Event vorbei ist.",
        "on_keep": "Heb diese E-Mail auf und gib den Link nur an dein Team weiter.",
        "on_why": "Du bekommst das, weil diese Adresse bei der Anfrage auf {host} eingetragen wurde. Sie ist auf unserer Seite jetzt gelöscht, das ist also unsere letzte E-Mail dazu.",
    },
}


@lru_cache(maxsize=1)
def _logo() -> bytes:
    return LOGO.read_bytes()


def safe_name(name: str) -> str:
    """The con's name if it is only a name, else nothing."""
    name = " ".join(str(name).split())
    return "" if LINKISH.search(name) else name[:80]


def days_text(start: str, end: str, lang: str) -> str:
    """"12 to 15 March 2027", "12. bis 15. März 2027"."""
    a, b = date.fromisoformat(start), date.fromisoformat(end)
    months, dot, to = MONTHS[lang], "." if lang == "de" else "", "bis" if lang == "de" else "to"

    def said(day: date, month: bool, year: bool) -> str:
        return f"{day.day}{dot}" + (f" {months[day.month - 1]}" if month else "") + (f" {day.year}" if year else "")

    if a == b:
        return said(a, True, True)
    return f"{said(a, a.month != b.month or a.year != b.year, a.year != b.year)} {to} {said(b, True, True)}"


def _letter(lang: str, subject: str, peek: str, title: str, lead: str, event: Tuple[str, str], button: Tuple[str, str],
            after: List[Any], why: str, imprint: str) -> Dict[str, Any]:
    """Words into both versions of a letter. ``event``: name (or nothing) and
    days. ``button``: its words and address. ``after``: the paragraphs under
    it, each a sentence, or (words, address) for a link of its own."""
    w = WORDS[lang]
    site, home = settings.site.name, settings.site.public_url
    name, when = event
    after = [part for part in after if part]
    # The site's name in brackets, so answers ("Re: [Weatherfur] ...") are easy to
    # tell apart in the operator's own inbox (the owner, 2026-12-28).
    subject = f"[{site}] {subject}"

    text = "\n\n".join([
        title,
        lead,
        f"{name}\n{when}" if name else when,
        f"{button[0]}:\n{button[1]}",
        *(part if isinstance(part, str) else f"{part[0]}:\n{part[1]}" for part in after),
        why,
        f"-- \n{site}, {home}" + (f"\n{w['imprint']}: {imprint}" if imprint else ""),
    ])

    def line(words: str, size: int = 16, colour: str = TEXT, above: int = 16) -> str:
        return (f'<p style="margin:{above}px 0 0;font-family:{FONT};font-size:{size}px;line-height:1.5;color:{colour};">'
                f"{words}</p>")

    e = escape

    def shown(part: Any) -> str:
        if isinstance(part, str):
            return line(e(part))
        return line(f'<a href="{e(part[1])}" style="color:{BLUE};font-weight:700;">{e(part[0])}</a>', above=6)

    foot = f'<a href="{e(home)}" style="color:{TEXT};">{e(site)}</a>'
    if imprint:
        foot += f' &nbsp; <a href="{e(imprint)}" style="color:{TEXT};">{e(w["imprint"])}</a>'
    about = (f'<strong style="font-size:18px;color:{INK};">{e(name)}</strong><br>' if name else "") + e(when)
    under = "\n".join(shown(part) for part in after)
    html = f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">
<meta name="supported-color-schemes" content="light">
<title>{e(subject)}</title>
</head>
<body style="margin:0;padding:0;background:{SKY};">
<div style="display:none;max-height:0;overflow:hidden;">{e(peek)}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="{SKY}" style="background:{SKY};">
<tr><td align="center" style="padding:20px 12px 28px;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:560px;">
<tr><td align="center" style="padding:0 0 12px;"><img src="cid:logo" width="112" height="112" alt="{e(site)}" style="display:block;border:0;font-family:{FONT};font-size:24px;font-weight:700;color:{INK};"></td></tr>
<tr><td bgcolor="{CARD}" style="background:{CARD};border-radius:14px;padding:28px 28px 30px;">
<h1 style="margin:0;font-family:{FONT};font-size:26px;line-height:1.2;font-weight:700;color:{INK};">{e(title)}</h1>
{line(e(lead), above=10)}
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin:22px 0 0;"><tr><td style="border-top:1px solid {RULE};border-bottom:1px solid {RULE};padding:14px 0;font-family:{FONT};font-size:16px;line-height:1.5;color:{TEXT};">{about}</td></tr></table>
<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="margin:24px 0 0;"><tr><td bgcolor="{BLUE}" style="background:{BLUE};border-radius:10px;"><a href="{e(button[1])}" style="display:inline-block;padding:13px 24px;font-family:{FONT};font-size:17px;font-weight:700;line-height:1.2;color:#ffffff;text-decoration:none;">{e(button[0])}</a></td></tr></table>
<div style="height:6px;line-height:6px;font-size:0;">&nbsp;</div>
{under}
</td></tr>
<tr><td style="padding:18px 28px 0;">
{line(e(why), 13, TEXT, 0)}
{line(foot, 13, TEXT, 10)}
</td></tr>
</table>
</td></tr>
</table>
</body>
</html>
"""
    return {"subject": subject, "text": text, "html": html, "images": {"logo": _logo()}}


def _about(item: Dict[str, Any], lang: str) -> Tuple[str, str]:
    return safe_name(item["name"]), days_text(item["start"], item["end"], lang)


def request_link(item: Dict[str, Any], link: str, lang: str, days: int, reply: bool, imprint: str = "") -> Dict[str, Any]:
    """The letter with the way back to a request. ``link`` holds the
    applicant's key; ``imprint`` is the Impressum's address, if there is one."""
    lang = lang if lang in WORDS else "en"
    w, site = WORDS[lang], settings.site.name
    name, when = _about(item, lang)
    return _letter(
        lang, w["subject"].format(name=name) if name else w["subject_plain"], w["peek"], w["title"],
        w["lead"].format(name=name or w["event"], site=site), (name, when), (w["button"], link),
        [w["can"], w["keep"], w["reply"] if reply else ""], w["why"].format(host=_host(), days=days), imprint)


def approved(item: Dict[str, Any], page: str, link: str, lang: str, reply: bool, imprint: str = "") -> Dict[str, Any]:
    """The letter that says the event is online. ``page`` is its page,
    ``link`` the way to change it, with a key in it."""
    lang = lang if lang in WORDS else "en"
    w, site = WORDS[lang], settings.site.name
    name, when = _about(item, lang)
    return _letter(
        lang, w["on_subject"].format(name=name) if name else w["on_subject_plain"], w["on_peek"], w["on_title"],
        w["on_lead"].format(name=name or w["on_event"], site=site), (name, when), (w["on_button"], page),
        [w["on_can"], (w["on_link"], link), w["on_after"], w["on_keep"], w["reply"] if reply else ""],
        w["on_why"].format(host=_host()), imprint)


def _host() -> str:
    return settings.site.public_url.split("://", 1)[-1].strip("/")
