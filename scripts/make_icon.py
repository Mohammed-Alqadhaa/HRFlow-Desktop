"""Generate the application icon (resources/hrflow.ico) and the checkbox tick image."""

from pathlib import Path

from PIL import Image, ImageDraw

RES = Path(__file__).resolve().parents[1] / "src" / "hrflow" / "resources"


def draw(size: int) -> Image.Image:
    s = size * 4
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, s - 1, s - 1], radius=s // 5, fill=(31, 111, 235, 255))
    # three "rows" of a sheet flowing into a check mark
    w = s // 12
    for i, y in enumerate((0.30, 0.48, 0.66)):
        d.rounded_rectangle(
            [s * 0.18, s * y, s * (0.58 - i * 0.08), s * y + w], radius=w // 2, fill=(255, 255, 255, 235)
        )
    d.line(
        [(s * 0.56, s * 0.60), (s * 0.68, s * 0.73), (s * 0.86, s * 0.40)],
        fill=(126, 231, 160, 255),
        width=int(w * 1.3),
        joint="curve",
    )
    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    RES.mkdir(parents=True, exist_ok=True)
    sizes = [16, 24, 32, 48, 64, 128, 256]
    imgs = [draw(n) for n in sizes]
    imgs[-1].save(RES / "hrflow.ico", sizes=[(n, n) for n in sizes])
    imgs[-1].save(RES / "hrflow.png")
    (RES / "check.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><path d="M3.5 8.5l3 3 6-7" '
        'fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
