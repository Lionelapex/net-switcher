"""Generate refined multi-resolution Windows icon (assets/NetSwitcher.ico) and PNG logos."""

from pathlib import Path
from PIL import Image, ImageDraw


def generate_icon(output_path: Path) -> None:
    size = 512
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Refined matte graphite squircle with subtle steel bezel
    draw.rounded_rectangle(
        [18, 18, size - 18, size - 18],
        radius=116,
        fill=(20, 23, 30, 255),
        outline=(79, 140, 255, 255),
        width=12,
    )
    draw.rounded_rectangle(
        [40, 40, size - 40, size - 40],
        radius=94,
        fill=(25, 28, 34, 255),
        outline=(44, 50, 62, 255),
        width=4,
    )

    # Top path (Ethernet - Refined Cobalt)
    cobalt = (91, 155, 255, 255)
    draw.line([(106, 168), (214, 168), (274, 256), (390, 256)], fill=cobalt, width=28, joint="curve")
    draw.ellipse([82, 144, 130, 192], fill=cobalt)

    # Bottom path (Wi-Fi / LTE - Calm Teal)
    teal = (56, 189, 176, 255)
    draw.line([(106, 344), (214, 344), (274, 256), (390, 256)], fill=teal, width=28, joint="curve")
    draw.ellipse([82, 320, 130, 368], fill=teal)

    # Combined output arrow (Crisp White/Silver)
    silver = (241, 245, 249, 255)
    draw.line([(274, 256), (378, 256)], fill=silver, width=30)
    draw.polygon([(362, 206), (434, 256), (362, 306)], fill=silver)
    draw.ellipse([246, 228, 302, 284], fill=(20, 23, 30, 255), outline=silver, width=10)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(
        output_path,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )

    logo_256 = img.resize((256, 256), Image.Resampling.LANCZOS)
    asset_png = output_path.parent / "logo.png"
    logo_256.save(asset_png, format="PNG")

    docs_png = output_path.parent.parent / "docs" / "images" / "logo.png"
    docs_png.parent.mkdir(parents=True, exist_ok=True)
    logo_256.save(docs_png, format="PNG")

    print(f"Generated {output_path}, {asset_png}, and {docs_png}")


if __name__ == "__main__":
    generate_icon(Path(__file__).resolve().parent / "assets" / "NetSwitcher.ico")
