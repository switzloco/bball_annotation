import os
from PIL import Image, ImageDraw, ImageFont

W, H = 1200, 630

def load_font(size: int, bold: bool = True):
    candidates = [
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/impact.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()

def draw_gradient(img: Image.Image, y0: int, y1: int, top_rgb, bot_rgb):
    draw = ImageDraw.Draw(img)
    for y in range(y0, y1):
        t = (y - y0) / max(1, (y1 - y0))
        r = int(top_rgb[0] + (bot_rgb[0] - top_rgb[0]) * t)
        g = int(top_rgb[1] + (bot_rgb[1] - top_rgb[1]) * t)
        b = int(top_rgb[2] + (bot_rgb[2] - top_rgb[2]) * t)
        draw.line([(0, y), (W, y)], fill=(r, g, b))

def make_card(out_path: str, title: str, subtitle: str, badge_text: str, accent_rgb, chips):
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    img = Image.new("RGB", (W, H), (14, 30, 50))
    draw = ImageDraw.Draw(img)

    # Bright California daylight sky
    horizon = 250
    draw_gradient(img, 0, horizon, (2, 132, 199), (186, 230, 253))
    # Sun glow
    draw.ellipse([960, 28, 1088, 156], fill=(254, 249, 195))
    draw.ellipse([980, 48, 1068, 136], fill=(253, 224, 71))
    # Clouds
    for cx, cy, rx in [(260, 75, 58), (305, 65, 68), (350, 78, 50), (740, 95, 52), (788, 86, 62)]:
        draw.ellipse([cx - rx, cy - 18, cx + rx, cy + 18], fill=(255, 255, 255))

    # Foothills
    draw.polygon([(0, horizon), (220, 175), (490, 225), (760, 165), (1050, 210), (W, 185), (W, horizon)], fill=(59, 107, 89))

    # Lush park lawn
    draw_gradient(img, horizon, H, (63, 132, 58), (28, 72, 32))
    # Tan path
    draw.rectangle([0, horizon - 4, W, horizon + 18], fill=(203, 179, 137))

    # Park trees silhouette
    trees = [(75, 225, 62, (22, 101, 52)), (160, 215, 54, (217, 119, 6)), (240, 228, 48, (234, 179, 8)),
             (965, 220, 56, (180, 83, 9)), (1050, 212, 66, (21, 128, 61)), (1135, 225, 58, (27, 94, 54))]
    for tx, ty, tr, col in trees:
        draw.rectangle([tx - 8, ty, tx + 8, horizon + 20], fill=(92, 60, 36))
        draw.ellipse([tx - tr, ty - tr, tx + tr, ty + tr], fill=col)

    # Chain-link fence line
    for fx in range(0, W + 40, 22):
        draw.line([(fx, horizon - 42), (fx + 42, horizon + 12)], fill=(226, 232, 240), width=1)
        draw.line([(fx + 42, horizon - 42), (fx, horizon + 12)], fill=(226, 232, 240), width=1)
    draw.line([(0, horizon - 42), (W, horizon - 42)], fill=(203, 213, 225), width=4)

    # 3D perspective emerald Campbell Park court
    draw.polygon([(210, 265), (990, 265), (1180, H), (20, H)], fill=(168, 176, 184))
    draw.polygon([(250, 276), (950, 276), (1125, H), (75, H)], fill=(39, 107, 89), outline=(254, 249, 195), width=5)
    # Terracotta key
    draw.polygon([(505, 276), (695, 276), (725, 455), (475, 455)], fill=(194, 65, 12), outline=(254, 249, 195), width=4)
    # 3PT arc
    draw.arc([295, 190, 905, 575], start=10, end=170, fill=(254, 249, 195), width=5)
    # FT circle
    draw.ellipse([510, 395, 690, 505], outline=(254, 249, 195), width=4)

    # Gooseneck pole + fan backboard + orange rim
    draw.line([(600, 268), (600, 155), (600, 130)], fill=(203, 213, 225), width=10)
    draw.rounded_rectangle([535, 105, 665, 175], radius=24, fill=(248, 250, 252), outline=(30, 41, 59), width=4)
    draw.rectangle([578, 134, 622, 168], outline=(234, 88, 12), width=3)
    draw.ellipse([582, 168, 618, 186], outline=(234, 88, 12), width=5)

    # Semi-transparent dark bottom scrim for crisp typography
    scrim = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(scrim)
    sd.rounded_rectangle([52, 260, W - 52, 586], radius=28, fill=(9, 17, 32, 210), outline=(*accent_rgb, 230), width=4)
    img = Image.alpha_composite(img.convert("RGBA"), scrim).convert("RGB")
    draw = ImageDraw.Draw(img)

    # Badge pill
    f_badge = load_font(26, True)
    draw.rounded_rectangle([88, 290, 88 + len(badge_text) * 16 + 38, 336], radius=23, fill=accent_rgb)
    draw.text((108, 299), badge_text, fill=(10, 18, 32), font=f_badge)

    # Title & subtitle
    f_title = load_font(76, True)
    f_sub = load_font(32, False)
    draw.text((88, 352), title, fill=(255, 255, 255), font=f_title)
    draw.text((90, 446), subtitle, fill=(226, 232, 240), font=f_sub)

    # Crew chips row
    f_chip = load_font(22, True)
    cx = 88
    for chip in chips:
        tw = int(draw.textlength(chip, font=f_chip)) + 28
        if cx + tw > W - 80:
            break
        draw.rounded_rectangle([cx, 508, cx + tw, 550], radius=21, fill=(20, 83, 45), outline=(110, 231, 183), width=2)
        draw.text((cx + 14, 517), chip, fill=(236, 253, 245), font=f_chip)
        cx += tw + 12

    img.save(out_path, "JPEG", quality=90)
    print(f"Wrote {out_path} ({os.path.getsize(out_path)} bytes)")

make_card(
    "c:/dev/bball_annotation/campbell-united-3d/public/og-campbell-park-3d.jpg",
    "CAMPBELL PARK 3D",
    "Play 5v5 Outdoor Pickup to 11 on Your Phone  •  1s & 2s",
    "LIVE 3D MOBILE GAME",
    (52, 211, 153),
    ["Josh", "Donnie", "Mo Atef", "Mo S", "Damien", "Kenny", "Robin", "Kevin"],
)

make_card(
    "c:/dev/bball_annotation/campbell-united-sim/public/og-campbell-sim.jpg",
    "CAMPBELL UNITED SIM",
    "Campbell Park × Majestic 2K  •  5v5 & Tactical Playbook Lab",
    "2.5D SIM & PLAYBOOK",
    (251, 191, 36),
    ["Campbell Park Crew", "Majestic 2K", "Deep 3PT Lab", "Custom Rosters"],
)
