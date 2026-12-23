"""Makes the Android app's icons and splash screens from frontend/public/icon-512.png and badge-96.png.

Run again after the app's icon changes:  python scripts/android-icons.py
"""
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "frontend" / "public"
RES = ROOT / "frontend" / "android" / "app" / "src" / "main" / "res"
BG = (230, 246, 255)  # the icon's own background
DENSITY = {"mdpi": 1, "hdpi": 1.5, "xhdpi": 2, "xxhdpi": 3, "xxxhdpi": 4}

icon = Image.open(PUBLIC / "icon-512.png").convert("RGBA")
badge = Image.open(PUBLIC / "badge-96.png").convert("RGBA")


def fit(size: int, share: float) -> Image.Image:
    """The icon on its background, drawn at `share` of a square canvas."""
    canvas = Image.new("RGBA", (size, size), BG + (255,))
    inner = round(size * share)
    canvas.alpha_composite(icon.resize((inner, inner), Image.LANCZOS), ((size - inner) // 2, (size - inner) // 2))
    return canvas


for name, k in DENSITY.items():
    folder = RES / f"mipmap-{name}"
    folder.mkdir(exist_ok=True)
    legacy = round(48 * k)
    fit(legacy, 1.0).convert("RGB").save(folder / "ic_launcher.png")
    mask = Image.new("L", (legacy, legacy), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, legacy - 1, legacy - 1), fill=255)
    round_icon = Image.new("RGBA", (legacy, legacy), (0, 0, 0, 0))
    round_icon.paste(fit(legacy, 1.1), (0, 0), mask)
    round_icon.save(folder / "ic_launcher_round.png")
    # Adaptive icon: 108dp, and the drop must sit inside the middle 66dp that every launcher shape keeps
    fit(round(108 * k), 0.95).save(folder / "ic_launcher_foreground.png")

    # Notification icon: white on clear, 24dp
    stat = RES / f"drawable-{name}"
    stat.mkdir(exist_ok=True)
    side = round(24 * k)
    badge.resize((side, side), Image.LANCZOS).save(stat / "ic_stat_squad.png")

    # Splash screens (Android 11 and older; newer phones show the icon on the background colour)
    for orient, (w, h) in {"port": (320, 480), "land": (480, 320)}.items():
        folder = RES / f"drawable-{orient}-{name}"
        folder.mkdir(exist_ok=True)
        w, h = round(w * k), round(h * k)
        splash = Image.new("RGB", (w, h), BG)
        side = round(min(w, h) * 0.45)
        splash.paste(icon.convert("RGB").resize((side, side), Image.LANCZOS), ((w - side) // 2, (h - side) // 2))
        splash.save(folder / "splash.png")

base = Image.new("RGB", (480, 320), BG)
base.paste(icon.convert("RGB").resize((144, 144), Image.LANCZOS), (168, 88))
base.save(RES / "drawable" / "splash.png")
print("Icons written to", RES)
