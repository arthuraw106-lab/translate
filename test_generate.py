"""
Generate a test manga page image with speech bubbles for testing.
"""
from PIL import Image, ImageDraw, ImageFont
import random

# Create a large manga-style page (~8000x1200 pixels, scroll format)
W, H = 8000, 1200
img = Image.new('RGB', (W, H), color=(255, 255, 255))
draw = ImageDraw.Draw(img)

# Draw panel borders
panels = [
    (50, 50, 2500, 1150),    # Panel 1 (wide)
    (2650, 50, 5300, 550),   # Panel 2 (top right)
    (2650, 600, 5300, 1150), # Panel 3 (bottom right)
    (5450, 50, 7950, 550),   # Panel 4
    (5450, 600, 7950, 1150), # Panel 5
]

for px, py, px2, py2 in panels:
    draw.rectangle([px, py, px2, py2], outline=(0, 0, 0), width=4)
    # Fill with slightly off-white (like scanned paper)
    draw.rectangle([px+2, py+2, px2-2, py2-2], fill=(248, 246, 242))

# Draw speech bubbles (ellipses)
bubbles = [
    # Panel 1 bubbles
    (200, 100, 900, 350),       # Top-left bubble
    (1200, 100, 2000, 400),     # Top-right bubble
    (500, 600, 1500, 950),      # Bottom bubble

    # Panel 2 bubbles
    (2800, 80, 3800, 280),
    (4000, 80, 5100, 300),
    (3000, 320, 4200, 520),

    # Panel 3 bubbles
    (2800, 650, 4000, 900),
    (4200, 700, 5100, 1050),

    # Panel 4 bubbles
    (5600, 80, 6800, 280),
    (7000, 100, 7800, 350),

    # Panel 5 bubbles
    (5600, 650, 6600, 900),
    (6800, 650, 7700, 1050),
]

# Sample manga dialogue
texts = [
    "Hey, are you listening to me?",
    "I told you already... it's not that simple.",
    "What do you mean? We've been waiting for hours!",
    "The guild master will arrive soon.",
    "I heard he's the strongest in the north.",
    "Don't underestimate him. He's not like the others.",
    "Tch. Whatever. Let's just get this over with.",
    "Wait! Look over there!",
    "Is that... him?",
    "Hahahaha! Finally! I've been waiting for this moment!",
    "Stay back. This is going to get dangerous.",
    "I don't care how strong he is. I'm not backing down.",
]

# Load font for the text
try:
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 28)
except:
    font = ImageFont.load_default()

for i, (bx, by, bx2, by2) in enumerate(bubbles):
    # Draw white ellipse (speech bubble)
    draw.ellipse([bx, by, bx2, by2], fill=(255, 255, 255), outline=(0, 0, 0), width=3)

    # Add tail (small triangle pointing to speaker location)
    tail_x = bx + (bx2 - bx) // 2 + random.randint(-50, 50)
    tail_y = by2
    draw.polygon([(tail_x-15, tail_y), (tail_x+15, tail_y), (tail_x, tail_y+25)],
                 fill=(255, 255, 255), outline=(0, 0, 0))

    # Write text
    text = texts[i % len(texts)]
    # Simple word wrap
    words = text.split()
    lines = []
    current = ""
    max_w = bx2 - bx - 40
    for word in words:
        test = f"{current} {word}".strip()
        try:
            bbox = font.getbbox(test)
            tw = bbox[2] - bbox[0]
        except:
            tw = len(test) * 14
        if tw <= max_w:
            current = test
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)

    # Draw text centered
    y_offset = by + (by2 - by - len(lines) * 38) // 2
    for line in lines:
        try:
            bbox = font.getbbox(line)
            tw = bbox[2] - bbox[0]
        except:
            tw = len(line) * 14
        tx = bx + (bx2 - bx - tw) // 2
        draw.text((tx, y_offset), line, fill=(0, 0, 0), font=font)
        y_offset += 38

# Draw sound effect
draw.text((6000, 400), "💥 BANG!", fill=(200, 50, 50), font=font)
draw.text((1500, 1050), "💨 WHOOSH...", fill=(100, 100, 100), font=font)

img.save("/tmp/test_manga_page.png", quality=95)
print(f"Test image created: 8000x1200 px, {len(bubbles)} bubbles")
print(f"File: /tmp/test_manga_page.png")