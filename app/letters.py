"""What the site's emails say and look like (2026-12-28).

One letter so far: the way back to a con's request (app/applications.py).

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
from typing import Any, Dict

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


def request_link(item: Dict[str, Any], link: str, lang: str, days: int, reply: bool, imprint: str = "") -> Dict[str, Any]:
    """The letter with the way back to a request. ``link`` holds the
    applicant's key; ``imprint`` is the Impressum's address, if there is one."""
    lang = lang if lang in WORDS else "en"
    w = WORDS[lang]
    name = safe_name(item["name"])
    site = settings.site.name
    host = settings.site.public_url.split("://", 1)[-1].strip("/")
    # The site's name in brackets, so answers ("Re: [Weatherfur] ...") are easy to
    # tell apart in the operator's own inbox (the owner, 2026-12-28).
    subject = f"[{site}] " + (w["subject"].format(name=name) if name else w["subject_plain"])
    lead = w["lead"].format(name=name or w["event"], site=site)
    when = days_text(item["start"], item["end"], lang)
    why = w["why"].format(host=host, days=days)

    text = "\n\n".join(part for part in (
        w["title"],
        lead,
        f"{name}\n{when}" if name else when,
        f"{w['button']}:\n{link}",
        w["can"],
        w["keep"],
        w["reply"] if reply else "",
        why,
        f"-- \n{site}, {settings.site.public_url}" + (f"\n{w['imprint']}: {imprint}" if imprint else ""),
    ) if part)

    def line(words: str, size: int = 16, colour: str = TEXT, above: int = 16) -> str:
        return (f'<p style="margin:{above}px 0 0;font-family:{FONT};font-size:{size}px;line-height:1.5;color:{colour};">'
                f"{words}</p>")

    e = escape
    foot = f'<a href="{e(settings.site.public_url)}" style="color:{TEXT};">{e(site)}</a>'
    if imprint:
        foot += f' &nbsp; <a href="{e(imprint)}" style="color:{TEXT};">{e(w["imprint"])}</a>'
    event = (f'<strong style="font-size:18px;color:{INK};">{e(name)}</strong><br>' if name else "") + e(when)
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
<div style="display:none;max-height:0;overflow:hidden;">{e(w["peek"])}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="{SKY}" style="background:{SKY};">
<tr><td align="center" style="padding:20px 12px 28px;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:560px;">
<tr><td align="center" style="padding:0 0 12px;"><img src="cid:logo" width="112" height="112" alt="{e(site)}" style="display:block;border:0;font-family:{FONT};font-size:24px;font-weight:700;color:{INK};"></td></tr>
<tr><td bgcolor="{CARD}" style="background:{CARD};border-radius:14px;padding:28px 28px 30px;">
<h1 style="margin:0;font-family:{FONT};font-size:26px;line-height:1.2;font-weight:700;color:{INK};">{e(w["title"])}</h1>
{line(e(lead), above=10)}
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin:22px 0 0;"><tr><td style="border-top:1px solid {RULE};border-bottom:1px solid {RULE};padding:14px 0;font-family:{FONT};font-size:16px;line-height:1.5;color:{TEXT};">{event}</td></tr></table>
<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="margin:24px 0 0;"><tr><td bgcolor="{BLUE}" style="background:{BLUE};border-radius:10px;"><a href="{e(link)}" style="display:inline-block;padding:13px 24px;font-family:{FONT};font-size:17px;font-weight:700;line-height:1.2;color:#ffffff;text-decoration:none;">{e(w["button"])}</a></td></tr></table>
{line(e(w["can"]), above=22)}
{line(e(w["keep"]))}
{line(e(w["reply"])) if reply else ""}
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
