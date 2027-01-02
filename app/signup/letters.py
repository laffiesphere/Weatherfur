"""What the site's emails say and look like (2026-12-28).

Five letters to a con that asked to be listed (app/signup/applications.py): the
way back to its request; that its event is online, with the way to change it
from then on; that it was declined; a new link when the old one is lost
(app/signup/applinks.py); and, only to a con that lets us keep its address, what
became of a change. Those with a link say in bold that the email is worth
keeping. Two more go to developers who ask for an API token (``KEY_WORDS``).

**The look** is the site by day, open: words on the sky's own colour, a thin
line before the small print, one dark button. No card, no coloured box (the
owner, 2026-12-28). An event that is online brings its own banner and colours
(app/cons/look.py). Tables and inline styles, because that is what mail programs
understand; one column, 600 px wide at most, so a phone needs nothing of its
own. The pictures travel inside the email. Nothing is loaded from anywhere, so
opening it tells nobody anything.

**The words** go to an address someone typed into a public form, perhaps a
stranger's. So until the admin said yes a letter carries none of the
applicant's own text but the name, and that only if no mail program could make
a link of it: this must not become a way to send people one's advertising in
Weatherfur's name.
"""

from __future__ import annotations

import io
import re
from datetime import date
from functools import lru_cache
from html import escape
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageOps

from app.cons import look
from app.signup import applook
from app.config import settings

LOGO = Path(__file__).resolve().parents[2] / "static" / "brand" / "mail-logo.png"

INK = "#0f1720"
TEXT = "#2a3340"
#: Ground, thin line, links: the foot of the day's sky.
PLAIN = ("#d6e6f6", "#a9c1db", "#2457b5")
FONT = "Signika,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"

#: What a mail program might turn into a link, a phone number or a mention.
LINKISH = re.compile(r"[@/\\<>\[\]]|\w\.\w|www|https?|\d{6,}", re.I)

MONTHS = {
    "en": ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"),
    "de": ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"),
}

WORDS = {
    "en": {
        "event": "your event",
        "reply": "Questions? Just reply.",
        "imprint": "Impressum",
        "keep": "Keep this email.",
        "team": "Share the link only with your team.",
        "again": "You can get a new link at {host}/add-event at any time.",
        "subject": "Your request for {name}",
        "subject_plain": "Your request",
        "peek": "Change the details, add a banner or see our answer.",
        "title": "We have your request",
        "lead": "Thank you for wanting {name} on {site}. We read every request ourselves and answer by email.",
        "can": "Until then you can change everything, and add a banner, your logo and your colours.",
        "button": "Open your event",
        "keep_sent": "The button is your way back to your event.",
        "why": "Someone entered this address at {host}. If that was not you, ignore this email: nothing goes online without our check, and we delete the address when we decide, after {days} days at the latest.",
        "why_keep": "Someone entered this address at {host}. If that was not you, ignore this email: nothing goes online without our check. You allowed us to keep the address while your event is listed. If we do not list it, we delete the address when we decide, after {days} days at the latest.",
        "on_title": "{name} is online",
        "on_title_plain": "Your event is online",
        "on_peek": "Your event has its page. Here is the link to change it later.",
        "on_lead": "Your event has its own page now, with the weather for {venue}.",
        "on_venue": "your venue",
        "on_button": "See your page",
        "on_link": "Change your event",
        "on_keep": "With the second link you can change the dates, the place, the pictures and the colours until your event is over. We look at every change before it goes online.",
        "on_why": "This address was entered with the request at {host}. We have deleted it now, and only write again if you ask for a new link.",
        "kept_why": "You allowed us to keep this address while your event is listed, for news about it or changed terms. You can stop that on your event's page.",
        "no_subject": "Our answer for {name}",
        "no_subject_plain": "Our answer to your request",
        "no_peek": "We did not add your event this time.",
        "no_title": "We did not add {name}",
        "no_title_plain": "We did not add your event",
        "no_lead": "Thank you for asking us. This time we decided not to.",
        "note": "Our note: {note}",
        "no_button": "Send a new request",
        "no_why": "This address was entered with the request at {host}. We have deleted it now, so this is our last email about it.",
        "new_title": "Your new link",
        "new_peek": "It opens what you sent us, so you can change it.",
        "new_lead": "With it you can see and change what you sent us.",
        "new_open": "Open {name}",
        "new_why": "Someone asked for it with this address at {host}. If that was not you, ignore this email: nobody else got the link.",
        "yes_title": "Your change is online",
        "yes_lead": "We have put your change to {name} on its page.",
        "not_title": "We did not take over your change",
        "not_lead": "The page of {name} stays as it was.",
        "not_can": "You can send another change with the link you have.",
    },
    "de": {
        "event": "dein Event",
        "reply": "Fragen? Antworte einfach.",
        "imprint": "Impressum",
        "keep": "Heb diese E-Mail auf.",
        "team": "Gib den Link nur an dein Team weiter.",
        "again": "Einen neuen Link bekommst du jederzeit auf {host}/add-event.",
        "subject": "Deine Anfrage für {name}",
        "subject_plain": "Deine Anfrage",
        "peek": "Angaben ändern, ein Banner hinzufügen oder unsere Antwort sehen.",
        "title": "Deine Anfrage ist da",
        "lead": "Danke, dass du {name} auf {site} haben möchtest. Wir lesen jede Anfrage selbst und antworten per E-Mail.",
        "can": "Bis dahin kannst du alles ändern und ein Banner, euer Logo und eure Farben hinzufügen.",
        "button": "Event öffnen",
        "keep_sent": "Der Link im Knopf bringt dich zurück zu deinem Event.",
        "why": "Jemand hat diese Adresse auf {host} eingetragen. Warst du das nicht, ignoriere diese E-Mail: Ohne unsere Prüfung geht nichts online, und wir löschen die Adresse, sobald wir entschieden haben, spätestens nach {days} Tagen.",
        "why_keep": "Jemand hat diese Adresse auf {host} eingetragen. Warst du das nicht, ignoriere diese E-Mail: Ohne unsere Prüfung geht nichts online. Du hast erlaubt, dass wir die Adresse behalten, solange dein Event gelistet ist. Nehmen wir es nicht auf, löschen wir sie mit der Entscheidung, spätestens nach {days} Tagen.",
        "on_title": "{name} ist online",
        "on_title_plain": "Dein Event ist online",
        "on_peek": "Dein Event hat seine Seite. Hier ist der Link, um es später zu ändern.",
        "on_lead": "Dein Event hat jetzt eine eigene Seite, mit dem Wetter für {venue}.",
        "on_venue": "euren Veranstaltungsort",
        "on_button": "Zur Seite",
        "on_link": "Event ändern",
        "on_keep": "Mit dem zweiten Link kannst du die Tage, den Ort, die Bilder und die Farben ändern, bis dein Event vorbei ist. Wir sehen uns jede Änderung an, bevor sie online geht.",
        "on_why": "Diese Adresse wurde bei der Anfrage auf {host} eingetragen. Wir haben sie jetzt gelöscht und schreiben nur noch, wenn du einen neuen Link anforderst.",
        "kept_why": "Du hast erlaubt, dass wir diese Adresse behalten, solange dein Event gelistet ist: für Neues dazu oder geänderte Bedingungen. Auf der Seite deines Events kannst du das beenden.",
        "no_subject": "Unsere Antwort zu {name}",
        "no_subject_plain": "Unsere Antwort auf deine Anfrage",
        "no_peek": "Diesmal haben wir dein Event nicht aufgenommen.",
        "no_title": "Wir haben {name} nicht aufgenommen",
        "no_title_plain": "Wir haben dein Event nicht aufgenommen",
        "no_lead": "Danke für deine Anfrage. Diesmal haben wir uns dagegen entschieden.",
        "note": "Unsere Notiz: {note}",
        "no_button": "Neue Anfrage senden",
        "no_why": "Diese Adresse wurde bei der Anfrage auf {host} eingetragen. Wir haben sie jetzt gelöscht, das ist also unsere letzte E-Mail dazu.",
        "new_title": "Dein neuer Link",
        "new_peek": "Er öffnet deine Angaben, damit du sie ändern kannst.",
        "new_lead": "Damit kannst du deine Angaben ansehen und ändern.",
        "new_open": "{name} öffnen",
        "new_why": "Jemand hat ihn mit dieser Adresse auf {host} angefordert. Warst du das nicht, ignoriere diese E-Mail: Niemand sonst hat den Link bekommen.",
        "yes_title": "Deine Änderung ist online",
        "yes_lead": "Deine Änderung an {name} steht jetzt auf der Seite.",
        "not_title": "Deine Änderung haben wir nicht übernommen",
        "not_lead": "Die Seite von {name} bleibt, wie sie war.",
        "not_can": "Mit deinem Link kannst du eine andere Änderung schicken.",
    },
}


#: The two letters to a developer who asked for an API token
#: (app/apikeys/keyrequests.py). They carry no text of the applicant but a
#: plain name, like the others.
KEY_WORDS = {
    "en": {
        "subject": "Your API token",
        "peek": "Your request is approved. Open the link to get your token.",
        "title": "Your request is approved",
        "lead": "We approved your request for an API token{for_name}.",
        "how": "Open the page and press the button. It shows the token once. We keep only a hash of it, so copy it at once.",
        "button": "Get your token",
        "once": "The link works once, for {days} days.",
        "why": "Someone entered this address at {host}. If that was not you, ignore this email: the token is only made when the link is opened. Then the address moves from the request to the token, so that we can reach you about it.",
        "no_subject": "Your request for an API token",
        "no_peek": "We did not approve your request this time.",
        "no_title": "We did not approve your request",
        "no_lead": "Thank you for asking. This time we decided not to give out a token{for_name}.",
        "no_host": "You can host an instance of your own instead. The code is open.",
        "no_button": "About the API",
        "no_why": "This address was entered with the request at {host}. We have deleted it now, so this is our last email about it.",
    },
    "de": {
        "subject": "Dein API-Token",
        "peek": "Deine Anfrage ist angenommen. Öffne den Link, um dein Token zu holen.",
        "title": "Deine Anfrage ist angenommen",
        "lead": "Wir haben deine Anfrage für ein API-Token{for_name} angenommen.",
        "how": "Öffne die Seite und drücke den Knopf. Sie zeigt das Token genau einmal. Wir speichern nur einen Hash davon, also kopiere es gleich.",
        "button": "Token holen",
        "once": "Der Link funktioniert einmal, {days} Tage lang.",
        "why": "Jemand hat diese Adresse auf {host} eingetragen. Warst du das nicht, ignoriere diese E-Mail: Das Token entsteht erst, wenn der Link geöffnet wird. Dann zieht die Adresse von der Anfrage zum Token um, damit wir dich dazu erreichen können.",
        "no_subject": "Deine Anfrage für ein API-Token",
        "no_peek": "Diesmal haben wir deine Anfrage nicht angenommen.",
        "no_title": "Wir haben deine Anfrage nicht angenommen",
        "no_lead": "Danke für deine Anfrage. Diesmal haben wir uns entschieden, kein Token{for_name} zu vergeben.",
        "no_host": "Du kannst stattdessen eine eigene Instanz betreiben. Der Code ist offen.",
        "no_button": "Über die API",
        "no_why": "Diese Adresse wurde mit der Anfrage auf {host} eingetragen. Wir haben sie jetzt gelöscht, das ist also unsere letzte E-Mail dazu.",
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


class Bold(str):
    """The start of a paragraph that must not be missed."""


def _banner(webp: Optional[bytes], focus: int) -> bytes:
    """The con's banner as mail programs read it: a JPEG, three times as wide
    as high, cut where the page cuts it. b"" without one."""
    if not webp:
        return b""
    with Image.open(io.BytesIO(webp)) as opened:
        flat = Image.new("RGB", opened.size, "white")
        rgba = opened.convert("RGBA")
        flat.paste(rgba, mask=rgba.getchannel("A"))
    out = io.BytesIO()
    ImageOps.fit(flat, (1200, 400), Image.Resampling.LANCZOS, centering=(0.5, focus / 100)).save(out, "JPEG", quality=80, optimize=True)
    return out.getvalue()


def _colours(looks: Dict[str, Any]) -> Tuple[str, str, str]:
    """Ground, line and links in the event's own colours, as its page by day."""
    worn = applook.worn(looks)
    if not worn:
        return PLAIN
    day = look.palette(dict(worn))["day"]
    if dict(worn)["style"] == "accent":
        return PLAIN[0], PLAIN[1], day["--blue-soft"]
    return look.day_foot(worn), day["--n-700"], day["--blue-soft"]


def _letter(lang: str, subject: str, peek: str, title: str, when: str, lead: List[str], button: Tuple[str, str],
            after: List[Any], why: str, imprint: str, colours: Tuple[str, str, str] = PLAIN, banner: bytes = b"") -> Dict[str, Any]:
    """Words into both versions of a letter. ``when``: the line under the
    title. ``button``: its words and address. ``after``: the paragraphs under
    it: a sentence, (Bold, sentence), or (words, address) for a link."""
    w = WORDS[lang]
    site, home = settings.site.name, settings.site.public_url
    ground, rule, blue = colours
    lead, after = [part for part in lead if part], [part for part in after if part]
    # The site's name in brackets, so answers ("Re: [Weatherfur] ...") are easy to
    # tell apart in the operator's own inbox (the owner, 2026-12-28).
    subject = f"[{site}] {subject}"

    def said(part: Any) -> str:
        if isinstance(part, str):
            return part
        return " ".join(part) if isinstance(part[0], Bold) else f"{part[0]}:\n{part[1]}"

    text = "\n\n".join([
        title + (f"\n{when}" if when else ""),
        *lead,
        f"{button[0]}:\n{button[1]}",
        *(said(part) for part in after),
        why,
        f"-- \n{site}, {home}" + (f"\n{w['imprint']}: {imprint}" if imprint else ""),
    ])

    def line(words: str, above: int, size: int = 17, colour: str = TEXT) -> str:
        return (f'<p style="margin:{above}px 0 0;font-family:{FONT};font-size:{size}px;line-height:1.5;color:{colour};">'
                f"{words}</p>")

    e = escape

    def shown(part: Any) -> str:
        if isinstance(part, str):
            return line(e(part), 10)
        if isinstance(part[0], Bold):
            return line(f'<strong style="color:{INK};">{e(part[0])}</strong> {e(part[1])}', 26)
        return line(f'<a href="{e(part[1])}" style="color:{blue};font-weight:700;">{e(part[0])}</a>', 18, 18)

    foot = f'<a href="{e(home)}" style="color:{TEXT};">{e(_host())}</a>'
    if imprint:
        foot += f' &nbsp; <a href="{e(imprint)}" style="color:{TEXT};">{e(w["imprint"])}</a>'
    top = ('<tr><td><img src="cid:banner" width="600" alt="" style="display:block;width:100%;height:auto;border:0;"></td></tr>\n'
           if banner else "")
    html = f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">
<meta name="supported-color-schemes" content="light">
<title>{e(subject)}</title>
</head>
<body style="margin:0;padding:0;background:{ground};">
<div style="display:none;max-height:0;overflow:hidden;">{e(peek)}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="{ground}" style="background:{ground};">
<tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:600px;">
{top}<tr><td align="left" style="padding:28px 24px 36px;">
<img src="cid:logo" width="88" height="88" alt="{e(site)}" style="display:block;border:0;margin-left:-4px;font-family:{FONT};font-size:24px;font-weight:700;color:{INK};">
<h1 style="margin:22px 0 0;font-family:{FONT};font-size:32px;line-height:1.15;font-weight:700;color:{INK};">{e(title)}</h1>
{line(e(when), 6, 17, INK) if when else ""}
{"".join(line(e(part), 10 if n else 20) for n, part in enumerate(lead))}
<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="margin:26px 0 0;"><tr><td bgcolor="{INK}" style="background:{INK};border-radius:3px;"><a href="{e(button[1])}" style="display:inline-block;padding:14px 24px;font-family:{FONT};font-size:18px;font-weight:700;line-height:1.2;color:#ffffff;text-decoration:none;">{e(button[0])}</a></td></tr></table>
{"".join(shown(part) for part in after)}
<div style="margin:32px 0 0;border-top:1px solid {rule};font-size:0;line-height:0;">&nbsp;</div>
{line(e(why), 14, 14)}
{line(foot, 8, 14)}
</td></tr>
</table>
</td></tr>
</table>
</body>
</html>
"""
    return {"subject": subject, "text": text, "html": html, "images": {"logo": _logo(), **({"banner": banner} if banner else {})}}


def _named(w: Dict[str, str], key: str, name: str) -> str:
    return w[key].format(name=name) if name else w[f"{key}_plain"]


def _about(item: Dict[str, Any], lang: str) -> Tuple[str, str]:
    return safe_name(item["name"]), days_text(item["start"], item["end"], lang)


def _where(item: Dict[str, Any], lang: str) -> str:
    """The days and the place: only once the admin has read the place."""
    return ", ".join(part for part in (days_text(item["start"], item["end"], lang), item.get("venue"), item.get("city")) if part)


def request_link(item: Dict[str, Any], link: str, lang: str, days: int, reply: bool, imprint: str = "") -> Dict[str, Any]:
    """The letter with the way back to a request. ``link`` holds the
    applicant's key; ``imprint`` is the Impressum's address, if there is one."""
    lang = lang if lang in WORDS else "en"
    w = WORDS[lang]
    name, when = _about(item, lang)
    return _letter(
        lang, _named(w, "subject", name), w["peek"], w["title"], when,
        [w["lead"].format(name=name or w["event"], site=settings.site.name), w["can"]], (w["button"], link),
        [(Bold(w["keep"]), f"{w['keep_sent']} {w['team']}"), w["reply"] if reply else ""],
        w["why_keep" if item.get("keep") else "why"].format(host=_host(), days=days), imprint)


def approved(item: Dict[str, Any], page: str, link: str, lang: str, reply: bool, imprint: str = "",
             banner: Optional[bytes] = None) -> Dict[str, Any]:
    """The letter that says the event is online. ``page`` is its page,
    ``link`` the way to change it, with a key in it; ``banner`` the con's."""
    lang = lang if lang in WORDS else "en"
    w = WORDS[lang]
    name, _when = _about(item, lang)
    title, looks = _named(w, "on_title", name), applook.of(item)
    return _letter(
        lang, title, w["on_peek"], title, _where(item, lang),
        [w["on_lead"].format(venue=item.get("venue") or w["on_venue"])], (w["on_button"], page),
        [(w["on_link"], link), (Bold(w["keep"]), f"{w['on_keep']} {w['team']}"), w["reply"] if reply else ""],
        w["kept_why" if item.get("keep") else "on_why"].format(host=_host()), imprint, _colours(looks), _banner(banner, looks["cover_focus"]))


def declined(item: Dict[str, Any], note: str, again: str, lang: str, reply: bool, imprint: str = "") -> Dict[str, Any]:
    """The letter that says no, with the admin's ``note`` if there is one."""
    lang = lang if lang in WORDS else "en"
    w = WORDS[lang]
    name, when = _about(item, lang)
    note = " ".join(note.split())
    return _letter(
        lang, _named(w, "no_subject", name), w["no_peek"], _named(w, "no_title", name), when,
        [w["no_lead"], w["note"].format(note=note) if note else ""], (w["no_button"], again),
        [w["reply"] if reply else ""], w["no_why"].format(host=_host()), imprint)


def changed(item: Dict[str, Any], page: str, note: str, taken: bool, lang: str, reply: bool, imprint: str = "") -> Dict[str, Any]:
    """What became of a change to an event that is online."""
    lang = lang if lang in WORDS else "en"
    w, which = WORDS[lang], "yes" if taken else "not"
    name, note = safe_name(item["name"]) or w["event"], " ".join(note.split())
    lead = w[f"{which}_lead"].format(name=name)
    return _letter(
        lang, w[f"{which}_title"], lead, w[f"{which}_title"], "",
        [lead, w["note"].format(note=note) if note else "", "" if taken else w["not_can"]], (w["on_button"], page),
        [w["reply"] if reply else ""], w["kept_why"], imprint)


def new_links(links: List[Tuple[Dict[str, Any], str]], lang: str, reply: bool, imprint: str = "") -> Dict[str, Any]:
    """The letter for a lost link: one request or event, or all of an address."""
    lang = lang if lang in WORDS else "en"
    w = WORDS[lang]
    (first, link), others = links[0], links[1:]
    more: List[Any] = []
    for item, address in others:
        name, when = _about(item, lang)
        more.append((f"{w['new_open'].format(name=name or w['event'])}, {when}", address))
    return _letter(
        lang, w["new_title"], w["new_peek"], w["new_title"], ", ".join(part for part in _about(first, lang) if part),
        [w["new_lead"]], (w["button"], link),
        [*more, (Bold(w["keep"]), f"{w['team']} {w['again'].format(host=_host())}"), w["reply"] if reply else ""],
        w["new_why"].format(host=_host()), imprint)


def api_approved(name: str, link: str, days: int, lang: str, reply: bool, imprint: str = "") -> Dict[str, Any]:
    """The way to the token, for a developer whose request was approved."""
    lang = lang if lang in KEY_WORDS else "en"
    w, common = KEY_WORDS[lang], WORDS[lang]
    plain = safe_name(name)
    return _letter(
        lang, w["subject"], w["peek"], w["title"], "",
        [w["lead"].format(for_name=f" ({plain})" if plain else ""), w["how"]], (w["button"], link),
        [(Bold(common["keep"]), w["once"].format(days=days)), common["reply"] if reply else ""],
        w["why"].format(host=_host()), imprint)


def api_declined(name: str, note: str, about: str, lang: str, reply: bool, imprint: str = "") -> Dict[str, Any]:
    """The answer no, with the admin's ``note`` if there is one."""
    lang = lang if lang in KEY_WORDS else "en"
    w, common = KEY_WORDS[lang], WORDS[lang]
    plain, note = safe_name(name), " ".join(note.split())
    return _letter(
        lang, w["no_subject"], w["no_peek"], w["no_title"], "",
        [w["no_lead"].format(for_name=f" ({plain})" if plain else ""), common["note"].format(note=note) if note else "", w["no_host"]],
        (w["no_button"], about), [common["reply"] if reply else ""], w["no_why"].format(host=_host()), imprint)


def _host() -> str:
    return settings.site.public_url.split("://", 1)[-1].strip("/")
