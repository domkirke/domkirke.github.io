"""Build the light images the site serves from the heavy originals in assets/images/posts/.

  assets/images/posts/<name>.<png|jpg|...>     originals: local only (git-ignored)
  assets/images/posts/thumbnails/<name>.jpg    900 px wide: every original, for the post grid (post.img)
  assets/images/posts/large/<name>.jpg         1600 px wide: only the ones a post links as
                                               /assets/images/posts/large/<name>.jpg

Only the generated folders are committed. Run it before committing a new post:

  python make_post_thumbnails.py            # build what is missing or older than its original
  python make_post_thumbnails.py --force    # rebuild everything
"""
import argparse
import re
from pathlib import Path

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "assets" / "images" / "posts"
POSTS = ROOT / "_posts"
EXTS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp"}
VARIANTS = {"thumbnails": 900, "large": 1600}
LINK = re.compile(r"/assets/images/posts/large/([^\"')\s]+?)\.jpg")


def originals() -> dict[str, Path]:
    out = {}
    for p in sorted(SRC.iterdir()):
        if p.is_file() and p.suffix.lower() in EXTS:
            if p.stem in out:
                raise SystemExit(f"two originals share the name {p.stem!r}: {out[p.stem].name}, {p.name}")
            out[p.stem] = p
    return out


def linked_large() -> set[str]:
    return {m for f in POSTS.glob("*") if f.is_file() for m in LINK.findall(f.read_text(errors="ignore"))}


def export(src: Path, dst: Path, width: int, quality: int):
    im = ImageOps.exif_transpose(Image.open(src))
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGB", im.size, "white")
        bg.paste(im, mask=im.getchannel("A"))
        im = bg
    im = im.convert("RGB")
    if im.width > width:
        im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
    dst.parent.mkdir(exist_ok=True)
    im.save(dst, "JPEG", quality=quality, optimize=True, progressive=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true", help="rebuild even when up to date")
    ap.add_argument("-q", "--quality", type=int, default=80)
    args = ap.parse_args()

    src = originals()
    jobs = {"thumbnails": set(src), "large": linked_large()}
    missing = jobs["large"] - set(src)
    if missing:
        print(f"warning: posts link large/ images with no original: {sorted(missing)}")

    built = before = after = 0
    for variant, names in jobs.items():
        for name in sorted(names & set(src)):
            s, d = src[name], SRC / variant / f"{name}.jpg"
            if args.force or not d.exists() or d.stat().st_mtime < s.stat().st_mtime:
                export(s, d, VARIANTS[variant], args.quality)
                built += 1
                before += s.stat().st_size
                after += d.stat().st_size
    for variant, names in jobs.items():  # drop outputs whose original or link is gone
        for d in (SRC / variant).glob("*.jpg") if (SRC / variant).is_dir() else []:
            if d.stem not in names:
                d.unlink()
                print(f"removed stale {variant}/{d.name}")
    mb = lambda b: f"{b / 1e6:.1f} MB"
    print(f"built {built} image(s)" + (f": {mb(before)} of originals -> {mb(after)}" if built else ""))


if __name__ == "__main__":
    main()
