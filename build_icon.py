"""Generate a crisp Obsidian-Gold multi-resolution Windows icon (assets/NetSwitcher.ico)."""

from pathlib import Path
from PIL import Image, ImageDraw


def generate_icon(output_path: Path) -> None:
    size = 512
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Matte obsidian rounded square with subtle gold bezel
    draw.rounded_rectangle(
        [18, 18, size - 18, size - 18],
        radius=112,
        fill=(10, 11, 14, 255),
        outline=(245, 158, 11, 255),
        width=16,
    )

    # Subtle inner ring
    draw.rounded_rectangle(
        [44, 44, size - 44, size - 44],
        radius=90,
        fill=(20, 24, 33, 255),
        outline=(35, 41, 56, 255),
        width=6,
    )

    # Top path (Ethernet - Electric Sky)
    sky = (56, 189, 248, 255)
    draw.line([(104, 166), (214, 166), (274, 256), (392, 256)], fill=sky, width=30, joint="curve")
    draw.ellipse([78, 140, 130, 192], fill=sky)

    # Bottom path (Wi-Fi / LTE - Warm Coral)
    coral = (251, 113, 133, 255)
    draw.line([(104, 346), (214, 346), (274, 256), (392, 256)], fill=coral, width=30, joint="curve")
    draw.ellipse([78, 320, 130, 372], fill=coral)

    # Combined output node + arrow (Amber Gold)
    gold = (245, 158, 11, 255)
    draw.line([(274, 256), (382, 256)], fill=gold, width=34)
    draw.polygon([(364, 202), (440, 256), (364, 310)], fill=gold)
    draw.ellipse([244, 226, 304, 286], fill=(248, 250, 252, 255), outline=gold, width=11)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(
        output_path,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    png_path = output_path.parent.parent / "docs" / "images" / "logo.png"
    png_path.parent.mkdir(parents=True, exist_ok=True)
    img.resize((256, 256), Image.Resampling.LANCZOS).save(png_path, format="PNG")
    print(f"Generated icon at {output_path} and logo PNG at {png_path}")


if __name__ == "__main__":
    generate_icon(Path(__file__).resolve().parent / "assets" / "NetSwitcher.ico")
