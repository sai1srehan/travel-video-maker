"""Click-worthy YouTube thumbnail.

Style of popular travel channels:
  * the most striking frame of the video (sharp, colourful, well exposed), colour-boosted
  * dark gradient on the text side so the words stay readable on a phone
  * short hook in white, the place name huge in yellow, a red "N MUST-SEE PLACES" tag
Text is English only (Pillow can't lay out Telugu letters without libraqm).
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps, ImageStat

HERE = Path(__file__).parent
FONTS = [HERE / "assets" / "fonts" / "Anton-Regular.ttf", Path("C:/Windows/Fonts/impact.ttf"),
         Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")]
YELLOW, WHITE, RED, BLACK = (255, 214, 0), (255, 255, 255), (230, 33, 23), (0, 0, 0)


def _font_file():
    for f in FONTS:
        if f.exists():
            return str(f)
    raise FileNotFoundError("No thumbnail font found (assets/fonts/Anton-Regular.ttf is missing)")


def _score(path: Path) -> float:
    """Higher = better thumbnail: sharp detail, strong colour, neither too dark nor blown out."""
    try:
        im = Image.open(path).convert("RGB")
    except OSError:
        return -1
    im.thumbnail((320, 320))
    gray = im.convert("L")
    sharp = ImageStat.Stat(gray.filter(ImageFilter.FIND_EDGES)).stddev[0]
    sat = ImageStat.Stat(im.convert("HSV").getchannel("S")).mean[0]
    light = ImageStat.Stat(gray).mean[0]
    contrast = ImageStat.Stat(gray).stddev[0]
    exposure = 1.0 - min(abs(light - 125) / 125, 1.0)  # best around mid-grey
    return (sharp + 5) * (sat + 20) * (contrast + 10) * (0.3 + exposure)


def best_frame(candidates: list[Path]) -> Path | None:
    good = [p for p in candidates if Path(p).exists()]
    return max(good, key=_score) if good else None


def _fit(draw, text, font_file, max_w, max_h, start=400, stroke=0.06):
    size = start
    while size > 12:
        f = ImageFont.truetype(font_file, size)
        l, t, r, b = draw.textbbox((0, 0), text, font=f, stroke_width=int(size * stroke))
        if r - l <= max_w and b - t <= max_h:
            return f
        size = int(size * 0.94)
    return ImageFont.truetype(font_file, 12)


def _text(img, xy, text, font, fill, stroke_ratio=0.07):
    """Draw text with a thick black outline and a soft drop shadow. Returns the drawn box."""
    sw = max(3, int(font.size * stroke_ratio))
    shadow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    off = max(4, font.size // 18)
    ImageDraw.Draw(shadow).text((xy[0] + off, xy[1] + off), text, font=font, fill=(0, 0, 0, 200),
                                stroke_width=sw, stroke_fill=(0, 0, 0, 200))
    img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(off)))
    d = ImageDraw.Draw(img)
    d.text(xy, text, font=font, fill=fill, stroke_width=sw, stroke_fill=BLACK)
    return d.textbbox(xy, text, font=font, stroke_width=sw)


def make_thumbnail(candidates: list[Path], city: str, hook: str, places: int, out: Path,
                   size=(1280, 720), log=print) -> Path | None:
    src = best_frame(candidates)
    if not src:
        return None
    W, H = size
    portrait = H > W
    font_file = _font_file()

    img = ImageOps.fit(Image.open(src).convert("RGB"), (W, H), Image.LANCZOS)
    img = ImageEnhance.Color(img).enhance(1.35)
    img = ImageEnhance.Contrast(img).enhance(1.15)
    img = ImageEnhance.Sharpness(img).enhance(1.5).convert("RGBA")

    # Dark gradient behind the text (left side, or top for portrait)
    grad = Image.new("L", (W, H), 0)
    gd = ImageDraw.Draw(grad)
    span = int((H if portrait else W) * 0.68)
    for i in range(span):
        a = int(215 * (1 - i / span) ** 1.6)
        if portrait:
            gd.line([(0, i), (W, i)], fill=a)
        else:
            gd.line([(i, 0), (i, H)], fill=a)
    img.alpha_composite(Image.merge("RGBA", (*Image.new("RGB", (W, H), BLACK).split(), grad)))

    d = ImageDraw.Draw(img)
    margin = int(min(W, H) * 0.06)
    box_w = int(W * (0.88 if portrait else 0.56))
    gap = int(H * 0.015)

    def height(text, font, stroke=0.07):
        l, t, r, b = d.textbbox((0, 0), text, font=font, stroke_width=max(3, int(font.size * stroke)))
        return b

    # Fonts first, so the whole block can be measured and centred
    hook = (hook or "MUST VISIT!").upper().strip()
    hf = _fit(d, hook, font_file, box_w, int(H * (0.08 if portrait else 0.15)))
    name = city.upper().strip()
    max_h = int(H * (0.14 if portrait else 0.36))
    lines = [name]
    nf = _fit(d, name, font_file, box_w, max_h)
    if " " in name and nf.size < max_h * 0.55:  # long name: two big lines beat one tiny line
        words = name.split()
        cut = min(range(1, len(words)), key=lambda k: abs(len(" ".join(words[:k])) - len(" ".join(words[k:]))))
        lines = [" ".join(words[:cut]), " ".join(words[cut:])]
        nf = min((_fit(d, ln, font_file, box_w, int(max_h * 0.56)) for ln in lines), key=lambda f: f.size)
    tag = f"{places} MUST-SEE PLACES" if places > 1 else "TRAVEL GUIDE"
    tf = ImageFont.truetype(font_file, int(H * (0.035 if portrait else 0.07)))
    tl, tt, tr, tb = d.textbbox((0, 0), tag, font=tf)
    px, py = int(tf.size * 0.45), int(tf.size * 0.25)
    tag_h = (tb - tt) + 2 * py

    block = height(hook, hf) + gap + sum(height(ln, nf) + gap for ln in lines) + gap + tag_h
    y = margin + int(H * 0.04) if portrait else max(margin, (H - block) // 2)

    # 1) hook, white   2) place name, huge yellow   3) red tag
    y = _text(img, (margin, y), hook, hf, WHITE)[3] + gap
    for ln in lines:
        y = _text(img, (margin, y), ln, nf, YELLOW)[3] + gap
    y = min(y + gap, H - margin - tag_h)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([margin, y, margin + (tr - tl) + 2 * px, y + tag_h],
                        radius=int(tf.size * 0.3), fill=RED, outline=WHITE, width=max(2, tf.size // 14))
    d.text((margin + px - tl, y + py - tt), tag, font=tf, fill=WHITE)

    out = Path(out)
    img.convert("RGB").save(out, "JPEG", quality=92, optimize=True)
    if out.stat().st_size > 2_000_000:  # YouTube's thumbnail limit is 2 MB
        img.convert("RGB").save(out, "JPEG", quality=80, optimize=True)
    log(f"  thumbnail: frame {Path(src).name}")
    return out
