"""What the site's emails say and look like (2026-12-28).

Four letters, all to a con that asked to be listed (app/applications.py): the
way back to its request; that its event is online, with the way to change it
from then on; that it was declined; and a new link when the old one is lost
(app/applinks.py). Those with a link say in a box of
their own that the email is worth keeping (``KEEP``).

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
AMBER = "#fbe8c4"
AMBER_EDGE = "#e09a1f"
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
        "lead": "Thank you for wanting {name} on {site}. We read every request ourselves. We will email you our answer.",
        "event": "your event",
        "button": "Open your request",
        "can": "On your request's page you can change the details or take it back, until we decide.",
        "keep": "Keep this email. Its link opens your request, so share it only with your team. Lost it? Get a new one at {host}/add-event.",
        "reply": "Questions? Just reply to this email.",
        "why": "You get this because someone entered this address at {host}. If that was not you, you can ignore it: nothing goes online without our check, and we delete the address once we decide, or after {days} days at the latest.",
        "imprint": "Impressum",
        "important": "Important",
        "no_subject": "Our answer for {name}",
        "no_subject_plain": "Our answer to your request",
        "no_peek": "We did not add your event this time.",
        "no_title": "We did not add your event",
        "no_lead": "Thank you for asking us to add {name} to {site}. This time we decided not to.",
        "no_event": "your event",
        "no_note": "Our note: {note}",
        "no_button": "Send a new request",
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
        "on_keep": "Keep this email. With its link you can change your event, so share it only with your team. Lost it? Get a new one at {host}/add-event.",
        "on_why": "You get this because this address was entered with the request at {host}. It is now deleted from our site. We only write again if you ask for a new link.",
        "no_why": "You get this because this address was entered with the request at {host}. It is now deleted from our site, so this is our last email about it.",
        "new_subject": "Your new link",
        "new_peek": "It opens what you sent us, so you can change it.",
        "new_title": "Your new link",
        "new_lead": "With it you can see and change what you sent to {site}.",
        "new_event": "your event",
        "new_button": "Open it",
        "new_open": "Open {name}",
        "new_keep": "Keep this email, and share the link only with your team. You can get a new one at {host}/add-event at any time.",
        "new_why": "You get this because someone asked for it with this address at {host}. If that was not you, you can ignore it: nobody else got the link.",
    },
    "de": {
        "subject": "Deine Anfrage für {name}",
        "subject_plain": "Deine Anfrage",
        "peek": "Angaben ändern oder unsere Antwort sehen: auf der Seite deiner Anfrage.",
        "title": "Deine Anfrage ist da",
        "lead": "Danke, dass du {name} auf {site} haben möchtest. Wir lesen jede Anfrage selbst. Unsere Antwort bekommst du per E-Mail.",
        "event": "dein Event",
        "button": "Anfrage öffnen",
        "can": "Auf der Seite deiner Anfrage kannst du die Angaben ändern oder sie zurückziehen, bis wir entschieden haben.",
        "keep": "Heb diese E-Mail auf. Der Link darin öffnet deine Anfrage, gib ihn also nur an dein Team weiter. Verloren? Einen neuen bekommst du auf {host}/add-event.",
        "reply": "Fragen? Antworte einfach auf diese Mail.",
        "why": "Du bekommst das, weil jemand diese Adresse auf {host} eingetragen hat. Warst du das nicht, kannst du die E-Mail ignorieren: Ohne unsere Prüfung geht nichts online, und wir löschen die Adresse, sobald wir entschieden haben, spätestens nach {days} Tagen.",
        "imprint": "Impressum",
        "important": "Wichtig",
        "no_subject": "Unsere Antwort zu {name}",
        "no_subject_plain": "Unsere Antwort auf deine Anfrage",
        "no_peek": "Diesmal haben wir dein Event nicht aufgenommen.",
        "no_title": "Wir haben dein Event nicht aufgenommen",
        "no_lead": "Danke für deine Anfrage zu {name} auf {site}. Diesmal haben wir uns dagegen entschieden.",
        "no_event": "deinem Event",
        "no_note": "Unsere Notiz: {note}",
        "no_button": "Neue Anfrage senden",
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
        "on_keep": "Heb diese E-Mail auf. Mit dem Link darin lässt sich euer Event ändern, gib ihn also nur an dein Team weiter. Verloren? Einen neuen bekommst du auf {host}/add-event.",
        "on_why": "Du bekommst das, weil diese Adresse bei der Anfrage auf {host} eingetragen wurde. Sie ist auf unserer Seite jetzt gelöscht. Wir schreiben nur noch, wenn du einen neuen Link anforderst.",
        "no_why": "Du bekommst das, weil diese Adresse bei der Anfrage auf {host} eingetragen wurde. Sie ist auf unserer Seite jetzt gelöscht, das ist also unsere letzte E-Mail dazu.",
        "new_subject": "Dein neuer Link",
        "new_peek": "Er öffnet deine Angaben, damit du sie ändern kannst.",
        "new_title": "Dein neuer Link",
        "new_lead": "Damit kannst du deine Angaben auf {site} ansehen und ändern.",
        "new_event": "dein Event",
        "new_button": "Öffnen",
        "new_open": "{name} öffnen",
        "new_keep": "Heb diese E-Mail auf und gib den Link nur an dein Team weiter. Einen neuen bekommst du jederzeit auf {host}/add-event.",
        "new_why": "Du bekommst das, weil jemand ihn mit dieser Adresse auf {host} angefordert hat. Warst du das nicht, kannst du die E-Mail ignorieren: Niemand sonst hat den Link bekommen.",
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


class KEEP(str):
    """A paragraph that must not be missed: in a box, under "Important"."""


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
        *(f"{w['important']}: {part}" if isinstance(part, KEEP) else part if isinstance(part, str) else f"{part[0]}:\n{part[1]}" for part in after),
        why,
        f"-- \n{site}, {home}" + (f"\n{w['imprint']}: {imprint}" if imprint else ""),
    ])

    def line(words: str, size: int = 16, colour: str = TEXT, above: int = 16) -> str:
        return (f'<p style="margin:{above}px 0 0;font-family:{FONT};font-size:{size}px;line-height:1.5;color:{colour};">'
                f"{words}</p>")

    e = escape

    def shown(part: Any) -> str:
        if isinstance(part, KEEP):
            return ('<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin:22px 0 0;"><tr>'
                    f'<td bgcolor="{AMBER}" style="background:{AMBER};border-left:4px solid {AMBER_EDGE};border-radius:8px;padding:12px 16px;'
                    f'font-family:{FONT};font-size:16px;line-height:1.5;color:{INK};"><strong>{e(w["important"])}</strong><br>{e(part)}</td></tr></table>')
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
        [KEEP(w["keep"].format(host=_host())), w["can"], w["reply"] if reply else ""], w["why"].format(host=_host(), days=days), imprint)


def approved(item: Dict[str, Any], page: str, link: str, lang: str, reply: bool, imprint: str = "") -> Dict[str, Any]:
    """The letter that says the event is online. ``page`` is its page,
    ``link`` the way to change it, with a key in it."""
    lang = lang if lang in WORDS else "en"
    w, site = WORDS[lang], settings.site.name
    name, when = _about(item, lang)
    return _letter(
        lang, w["on_subject"].format(name=name) if name else w["on_subject_plain"], w["on_peek"], w["on_title"],
        w["on_lead"].format(name=name or w["on_event"], site=site), (name, when), (w["on_button"], page),
        [w["on_can"], (w["on_link"], link), KEEP(w["on_keep"].format(host=_host())), w["on_after"], w["reply"] if reply else ""],
        w["on_why"].format(host=_host()), imprint)


def declined(item: Dict[str, Any], note: str, again: str, lang: str, reply: bool, imprint: str = "") -> Dict[str, Any]:
    """The letter that says no, with the admin's ``note`` if there is one."""
    lang = lang if lang in WORDS else "en"
    w, site = WORDS[lang], settings.site.name
    name, when = _about(item, lang)
    note = " ".join(note.split())
    return _letter(
        lang, w["no_subject"].format(name=name) if name else w["no_subject_plain"], w["no_peek"], w["no_title"],
        w["no_lead"].format(name=name or w["no_event"], site=site) + (f" {w['no_note'].format(note=note)}" if note else ""),
        (name, when), (w["no_button"], again), [w["reply"] if reply else ""], w["no_why"].format(host=_host()), imprint)


def new_links(links: List[Tuple[Dict[str, Any], str]], lang: str, reply: bool, imprint: str = "") -> Dict[str, Any]:
    """The letter for a lost link: one request or event, or all of an address."""
    lang = lang if lang in WORDS else "en"
    w = WORDS[lang]
    (first, link), others = links[0], links[1:]
    more: List[Any] = []
    for item, address in others:
        name, when = _about(item, lang)
        more += [", ".join(part for part in (name, when) if part), (w["new_open"].format(name=name or w["new_event"]), address)]
    return _letter(
        lang, w["new_subject"], w["new_peek"], w["new_title"], w["new_lead"].format(site=settings.site.name),
        _about(first, lang), (w["new_button"], link), [*more, KEEP(w["new_keep"].format(host=_host())), w["reply"] if reply else ""],
        w["new_why"].format(host=_host()), imprint)


def _host() -> str:
    return settings.site.public_url.split("://", 1)[-1].strip("/")
