"""The Impressum (/impressum): who runs this instance (2026-12-26).

Weatherfur is run by many people, so the code knows nobody's name. The
operator's details come from ``imprint`` in config.json, in the instance's own
data directory; the config.json in this repository leaves them out on purpose,
since the image is built from it.

Published only when it is whole: a name, an address and an e-mail address.
Anything less, or a value still in [square brackets] like the example's, is
treated as nothing entered. The page then says so, the footers drop their link
and ``python -m app.cli check`` says what is missing. ``draft`` shows an
unfinished one under a clear notice, for trying it out.

Not legal advice, and no check that the details are right or sufficient.
"""

from __future__ import annotations

from html import escape
from pathlib import Path
from typing import List

from app.config import ImprintSettings

TEMPLATE = Path(__file__).resolve().parent / "imprint.html"


def _blank(value: str) -> bool:
    """Empty, or a placeholder nobody has replaced."""
    text = value.strip()
    return not text or "[" in text


def _lines(lines: List[str]) -> List[str]:
    return [line.strip() for line in lines if line.strip()]


def missing(entry: ImprintSettings) -> List[str]:
    """The keys without which it is not published. Names the keys, never
    their values: this ends up in terminals and logs."""
    out = []
    if _blank(entry.name):
        out.append("name")
    address = _lines(entry.address)
    # A street and a town at the least.
    if len(address) < 2 or any(_blank(line) for line in address):
        out.append("address")
    if _blank(entry.email) or "@" not in entry.email:
        out.append("email")
    for key in ("phone", "contact_url", "responsible_name"):
        value = getattr(entry, key)
        if value.strip() and _blank(value):
            out.append(key)
    if any(_blank(line) for line in _lines(entry.responsible_address)):
        out.append("responsible_address")
    return out


def started(entry: ImprintSettings) -> bool:
    """Whether anything was entered at all."""
    return bool(entry.name.strip() or _lines(entry.address) or entry.email.strip())


def published(entry: ImprintSettings) -> bool:
    return started(entry) and (entry.draft or not missing(entry))


def _said(key: str, german: str, tag: str = "span") -> str:
    """A label: German as served, the visitor's language once i18n.js runs."""
    return f'<{tag} data-i18n="{key}">{escape(german)}</{tag}>'


def _address(name: str, lines: List[str]) -> str:
    return "<address>" + "<br>".join(escape(line) for line in [name.strip(), *_lines(lines)] if line) + "</address>"


def _body(entry: ImprintSettings) -> str:
    if not published(entry):
        return f'<section class="card">{_said("imprint.none", "Wer diese Seite betreibt, hat hier noch nichts eingetragen.", "p")}</section>'
    parts = []
    if entry.draft:
        parts.append(f'<p class="imprint-draft" role="note">{_said("imprint.draft", "Entwurf: Die Angaben sind Platzhalter und noch nicht gültig.")}</p>')
    parts.append(_said("imprint.operator", "Angaben gemäß § 5 DDG und § 18 Abs. 1 MStV", "h2"))
    parts.append(_address(entry.name, entry.address))
    parts.append(_said("imprint.contact", "Kontakt", "h2"))
    contact = []
    if entry.email.strip():
        email = entry.email.strip()
        # Only a real address becomes a link; a draft's placeholder stays text.
        shown = escape(email) if _blank(email) or "@" not in email else f'<a href="mailto:{escape(email, quote=True)}">{escape(email)}</a>'
        contact.append(f'{_said("imprint.email", "E-Mail")}: {shown}')
    if entry.phone.strip():
        contact.append(f'{_said("imprint.phone", "Telefon")}: {escape(entry.phone.strip())}')
    url = entry.contact_url.strip()
    if url.startswith("https://"):
        contact.append(f'{_said("imprint.alsoAt", "Kontaktformular")}: <a href="{escape(url, quote=True)}" rel="noopener">{escape(url)}</a>')
    parts.append("<p>" + "<br>".join(contact) + "</p>")
    if entry.responsible_name.strip():
        parts.append(_said("imprint.responsible", "Verantwortlich für den Inhalt nach § 18 Abs. 2 MStV", "h2"))
        parts.append(_address(entry.responsible_name, entry.responsible_address or entry.address))
    return '<section class="card imprint">' + "\n".join(parts) + "</section>"


def page(entry: ImprintSettings) -> str:
    return TEMPLATE.read_text(encoding="utf-8").replace("<!--IMPRINT-->", _body(entry))
