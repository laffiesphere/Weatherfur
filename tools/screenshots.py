"""Make the README's pictures from a running Weatherfur.

    pip install playwright pillow && playwright install chromium
    python tools/screenshots.py --base http://localhost:8000 --event mff

Writes four WebP files to docs/screenshots/:

    site.webp     the front page on a desktop
    devices.webp  an event page on a desktop, with the same page on a phone in front
    kiosk.webp    the info kiosk lying on its side and standing on its end
    widget.webp   the widget alone, as it sits on someone else's page

Point --base at an instance you run (weatherfur.org itself sits behind a bot
check). The Staff menu, which only the home network sees, is left out, and so
are event cover photos: they are the organisers' or artists' pictures, not
ours to publish. Pick an --event whose forecast is open, so the pages show
real weather.
"""

from __future__ import annotations

import argparse
import asyncio
import io
import shutil
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent.parent

#: Injected into every page: no cover photos, no broadcast banner.
HIDE_CSS = "#ev-cover,.fw-broadcast{display:none!important}"


def find_chromium(given: str | None) -> str | None:
    if given:
        return given
    for name in ("chromium", "chromium-browser", "google-chrome"):
        path = shutil.which(name)
        if path:
            return path
    for path in ("/usr/lib/chromium/chromium",):
        if Path(path).exists():
            return path
    return None  # Playwright's own browser


async def shoot(browser, base: str, path: str, width: int, height: int, *,
                phone: bool = False, selector: str | None = None,
                transparent: bool = False, wait_ms: int = 5000, timezone: str = "Europe/Berlin") -> Image.Image:
    ctx = await browser.new_context(
        viewport={"width": width, "height": height},
        device_scale_factor=2,
        is_mobile=phone, has_touch=phone,
        timezone_id=timezone, locale="en-GB", color_scheme="light",
    )
    page = await ctx.new_page()

    async def no_staff(route):
        response = await route.fetch()
        try:
            data = await response.json()
            data["staff"] = False
            await route.fulfill(response=response, json=data)
        except Exception:
            await route.fulfill(response=response)

    await page.route("**/api/nav*", no_staff)
    await page.add_init_script(
        "document.addEventListener('DOMContentLoaded',()=>{const s=document.createElement('style');"
        f"s.textContent={HIDE_CSS!r};document.head.appendChild(s)}})"
    )
    try:
        await page.goto(base + path, wait_until="networkidle", timeout=60000)
    except Exception as exc:  # a page that keeps polling never idles
        print(f"  {path}: {exc.__class__.__name__}, taking it anyway")
    await page.wait_for_timeout(wait_ms)
    target = page.locator(selector).first if selector else page
    png = await target.screenshot(omit_background=transparent)
    await ctx.close()
    return Image.open(io.BytesIO(png)).convert("RGBA")


# ------------------------------------------------------------------ drawing


def rounded(img: Image.Image, radius: int) -> Image.Image:
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, img.width - 1, img.height - 1), radius, fill=255)
    out = img.copy()
    out.putalpha(mask)
    return out


def shadow(size, radius: int, blur: int, alpha: int = 90) -> Image.Image:
    pad = blur * 3
    sh = Image.new("RGBA", (size[0] + 2 * pad, size[1] + 2 * pad), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle((pad, pad, pad + size[0], pad + size[1]), radius, fill=(15, 23, 42, alpha))
    return sh.filter(ImageFilter.GaussianBlur(blur))


def framed(img: Image.Image, bezel: int, radius: int, colour=(17, 24, 39, 255)) -> Image.Image:
    """A device: the screen inside a dark bezel with round corners."""
    w, h = img.width + 2 * bezel, img.height + 2 * bezel
    frame = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(frame).rounded_rectangle((0, 0, w - 1, h - 1), radius, fill=colour)
    frame.alpha_composite(rounded(img, max(radius - bezel, 0)), (bezel, bezel))
    return frame


def place(canvas: Image.Image, item: Image.Image, xy, radius: int, blur: int = 24) -> None:
    sh = shadow(item.size, radius, blur)
    pad = blur * 3
    canvas.alpha_composite(sh, (xy[0] - pad, xy[1] - pad + blur // 2))
    canvas.alpha_composite(item, xy)


def fit_height(img: Image.Image, height: int) -> Image.Image:
    return img.resize((round(img.width * height / img.height), height), Image.LANCZOS)


def save(img: Image.Image, out: Path, width: int) -> None:
    if img.width > width:
        img = img.resize((width, round(img.height * width / img.width)), Image.LANCZOS)
    img.save(out, "WEBP", quality=84, method=6)
    print(f"  {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}  {img.width}x{img.height}  {out.stat().st_size // 1024} kB")


# ------------------------------------------------------------------ the pictures


async def main(args) -> None:
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    base = args.base.rstrip("/")
    ev = args.event
    async with async_playwright() as p:
        browser = await p.chromium.launch(executable_path=find_chromium(args.chromium), args=["--no-sandbox"])

        print("site")
        site = await shoot(browser, base, "/", 1440, 900)
        save(rounded(site, 24), out / "site.webp", 1600)

        print("devices")
        desk = await shoot(browser, base, f"/e/{ev}", 1440, 900)
        phone = await shoot(browser, base, f"/e/{ev}", 390, 844, phone=True)
        desk_f = framed(desk, 20, 36)
        phone_f = framed(phone, 22, 90)
        phone_f = fit_height(phone_f, round(desk_f.height * 0.92))
        margin = 80
        canvas = Image.new("RGBA", (desk_f.width + phone_f.width // 2 + 2 * margin,
                                    desk_f.height + 2 * margin), (0, 0, 0, 0))
        place(canvas, desk_f, (margin, margin), 36)
        place(canvas, phone_f, (canvas.width - phone_f.width - margin // 2,
                                canvas.height - phone_f.height - margin // 2), 80)
        save(canvas, out / "devices.webp", 1600)

        print("kiosk")
        wide = await shoot(browser, base, f"/e/{ev}/display", 1920, 1080)
        tall = await shoot(browser, base, f"/e/{ev}/display", 1080, 1920)
        wide_f = framed(wide, 36, 48)
        tall_f = framed(tall, 36, 48)
        tall_f = fit_height(tall_f, round(wide_f.height * 1.35))
        gap, margin = 120, 80
        canvas = Image.new("RGBA", (wide_f.width + tall_f.width + gap + 2 * margin,
                                    tall_f.height + 2 * margin), (0, 0, 0, 0))
        place(canvas, wide_f, (margin, (canvas.height - wide_f.height) // 2), 48, 30)
        place(canvas, tall_f, (margin + wide_f.width + gap, margin), 48, 30)
        save(canvas, out / "kiosk.webp", 1600)

        print("widget")
        widget = await shoot(browser, base, f"/embed?event={ev}", 520, 420,
                             selector="#widget", transparent=True)
        save(widget, out / "widget.webp", 1040)

        await browser.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", default="http://localhost:8000", help="the instance to photograph")
    ap.add_argument("--event", default="ef31", help="the event for the event page, kiosk and widget")
    ap.add_argument("--out", default=str(ROOT / "docs" / "screenshots"), help="where the pictures go")
    ap.add_argument("--chromium", help="a Chromium to use instead of Playwright's own")
    asyncio.run(main(ap.parse_args()))
