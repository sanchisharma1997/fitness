"""Makes the iPhone app's icon and launch screen from frontend/public/icon-512.png.

Apple wants one 1024 x 1024 icon with no transparency (it rounds the corners itself).
Run again after the app's icon changes:  python scripts/ios-icons.py
"""
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "frontend" / "public"
ASSETS = ROOT / "frontend" / "ios" / "App" / "App" / "Assets.xcassets"
BG = (230, 246, 255)  # the icon's own background, the same as Android's

icon = Image.open(PUBLIC / "icon-512.png").convert("RGBA")


def on_background(size: int, share: float) -> Image.Image:
    """The icon in the middle of a square of the background colour, with no transparency left."""
    canvas = Image.new("RGBA", (size, size), BG + (255,))
    inner = round(size * share)
    canvas.alpha_composite(icon.resize((inner, inner), Image.LANCZOS), ((size - inner) // 2, (size - inner) // 2))
    return canvas.convert("RGB")


on_background(1024, 1.0).save(ASSETS / "AppIcon.appiconset" / "AppIcon-512@2x.png")

# Launch screen: shown for a moment while the app opens. Same picture at all three scales.
splash = on_background(2732, 0.2)
for name in ("splash-2732x2732.png", "splash-2732x2732-1.png", "splash-2732x2732-2.png"):
    splash.save(ASSETS / "Splash.imageset" / name, optimize=True)
print("Icons written to", ASSETS)
