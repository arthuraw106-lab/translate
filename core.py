"""
Manga Translator Core Engine
Translation pipeline: panel detection → AI vision OCR + translation → render.

Two modes:
  - fast:  Whole image → AI → structured translation text
  - auto:  Panel detection → each panel → AI → overlay render on image
"""
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import base64
import io
import re
import time
from pathlib import Path
from openai import OpenAI
from concurrent.futures import ThreadPoolExecutor, as_completed

try:
    from config import *
except ImportError:
    FREEMODEL_API_KEY = "fe_oa_7af1aad756e51d0829100a672d38f713caa8cceaed4332e6"
    FREEMODEL_BASE_URL = "https://api.freemodel.dev/v1"
    FREEMODEL_MODEL = "gpt-5.5"
    FONT_REGULAR = "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"
    FONT_ARABIC = "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf"
    MAX_BUBBLE_SIZE = 512


class MangaTranslator:
    """Translate manga/manhwa pages using AI vision."""

    SUPPORTED_LANGUAGES = {
        "persian": "fa", "english": "en", "korean": "ko", "japanese": "ja",
        "chinese": "zh", "arabic": "ar", "turkish": "tr", "french": "fr",
        "german": "de", "spanish": "es", "russian": "ru", "hindi": "hi",
        "urdu": "ur", "indonesian": "id", "thai": "th", "vietnamese": "vi",
        "italian": "it", "portuguese": "pt", "dutch": "nl", "polish": "pl",
    }

    def __init__(self, target_lang="persian", source_lang=None,
                 api_key=None, base_url=None, model=None, max_workers=3):
        self.target_lang = target_lang.lower()
        self.source_lang = source_lang.lower() if source_lang else None
        self.max_workers = max_workers
        self.client = OpenAI(
            base_url=base_url or FREEMODEL_BASE_URL,
            api_key=api_key or FREEMODEL_API_KEY
        )
        self.model = model or FREEMODEL_MODEL
        self._font_path = FONT_ARABIC if self.target_lang in ("persian", "arabic", "urdu") else FONT_REGULAR

    # ── Panel Detection ──────────────────────────────────────────

    def detect_panels(self, image):
        """
        Detect panels in a manga/manhwa page using Hough line detection.

        Finds strong horizontal and vertical separator lines, clusters them,
        and extracts panel regions from the resulting grid.

        Returns list: [{"x":..., "y":..., "w":..., "h":..., "id": N}]
        """
        if isinstance(image, Image.Image):
            img = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
        else:
            img = image.copy()

        h, w = img.shape[:2]
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

        # Edge detection
        edges = cv2.Canny(gray, 50, 150, apertureSize=3)

        # Hough line detection - find panel borders
        hough_lines = cv2.HoughLinesP(
            edges, rho=1, theta=np.pi/180,
            threshold=150, minLineLength=min(w, h) * 0.25,
            maxLineGap=max(10, min(w, h) // 50)
        )

        if hough_lines is None:
            return [{"x": 0, "y": 0, "w": w, "h": h, "cx": w // 2, "cy": h // 2, "id": 1}]

        # Separate horizontal and vertical lines
        h_lines = []  # (y, x1, x2, length)
        v_lines = []  # (x, y1, y2, length)

        for line in hough_lines:
            pts = line.flatten()
            if len(pts) != 4:
                continue
            x1, y1, x2, y2 = pts
            dx = float(x2 - x1)
            dy = float(y2 - y1)
            length = np.sqrt(dx * dx + dy * dy)
            if length < 1:
                continue

            angle = abs(np.degrees(np.arctan2(dy, dx)))

            if angle < 20 or angle > 160:  # Horizontal
                span = abs(max(x1, x2) - min(x1, x2))
                if span > w * 0.25:  # Span at least 25% of image width
                    h_lines.append((min(y1, y2), min(x1, x2), max(x1, x2), length))
            elif 70 < angle < 110:  # Vertical
                span = abs(max(y1, y2) - min(y1, y2))
                if span > h * 0.30:  # Span at least 30% of image height
                    v_lines.append(((x1 + x2) // 2, min(y1, y2), max(y1, y2), length))

        # Cluster nearby lines (merge duplicates)
        def cluster_lines(lines, pos_idx, threshold=10):
            if not lines:
                return []
            lines.sort(key=lambda l: l[pos_idx])

            clusters = []
            current = [lines[0]]
            for line in lines[1:]:
                if abs(line[pos_idx] - current[-1][pos_idx]) < threshold:
                    current.append(line)
                else:
                    # Average the cluster
                    avg_pos = int(np.mean([l[pos_idx] for l in current]))
                    clusters.append(avg_pos)
                    current = [line]
            if current:
                avg_pos = int(np.mean([l[pos_idx] for l in current]))
                clusters.append(avg_pos)
            return clusters

        # Cluster to get unique panel divider positions
        h_positions = cluster_lines(h_lines, 0, threshold=max(5, h // 100))
        v_positions = cluster_lines(v_lines, 0, threshold=max(5, w // 100))

        # Add image boundaries
        h_splits = sorted(set([0] + h_positions + [h]))
        v_splits = sorted(set([0] + v_positions + [w]))

        # Filter: remove splits that are too close
        h_splits = [h_splits[0]] + [
            s for s in h_splits[1:-1]
            if s - h_splits[h_splits.index(s) - 1] > h * 0.02
        ] + [h_splits[-1]]

        v_splits = [v_splits[0]] + [
            s for s in v_splits[1:-1]
            if s - v_splits[v_splits.index(s) - 1] > w * 0.02
        ] + [v_splits[-1]]

        # Build panels from grid
        panels = []
        for yi in range(len(h_splits) - 1):
            for xi in range(len(v_splits) - 1):
                x1, x2 = v_splits[xi], v_splits[xi + 1]
                y1, y2 = h_splits[yi], h_splits[yi + 1]
                pw, ph = x2 - x1, y2 - y1
                if pw < 30 or ph < 30:
                    continue
                panels.append({
                    "x": x1, "y": y1, "w": pw, "h": ph,
                    "cx": (x1 + x2) // 2, "cy": (y1 + y2) // 2,
                })

        # Filter: remove very thin border strips and very tiny panels
        panels = [p for p in panels if p["w"] > w * 0.02 and p["h"] > h * 0.05]

        # Merge vertically adjacent panels in the same column
        # (same x-range, no full-width separator between them)
        if len(panels) > 1:
            # Group by x-column (panels with overlapping x ranges)
            panels.sort(key=lambda p: (p["x"], p["y"]))
            merged = []
            used = set()

            for i, p1 in enumerate(panels):
                if i in used:
                    continue
                merged_panel = dict(p1)
                for j, p2 in enumerate(panels[i+1:], i+1):
                    if j in used:
                        continue
                    # Check if same column (x-overlap > 50%)
                    x_overlap = min(p1["x"] + p1["w"], p2["x"] + p2["w"]) - max(p1["x"], p2["x"])
                    if x_overlap > min(p1["w"], p2["w"]) * 0.5:
                        # Check if adjacent (y gap < 20px)
                        gap = p2["y"] - (p1["y"] + p1["h"])
                        if 0 <= gap < 20:
                            # Merge: extend to include p2
                            merged_panel["h"] = (p2["y"] + p2["h"]) - merged_panel["y"]
                            merged_panel["cy"] = merged_panel["y"] + merged_panel["h"] // 2
                            used.add(j)
                merged.append(merged_panel)
                used.add(i)
            panels = merged

        if not panels:
            return [{"x": 0, "y": 0, "w": w, "h": h, "cx": w // 2, "cy": h // 2, "id": 1}]

        # Sort top-to-bottom, left-to-right
        panels.sort(key=lambda p: (p["y"], p["x"]))
        for i, p in enumerate(panels):
            p["id"] = i + 1

        return panels

    def _split_into_strips(self, image, max_height=800):
        """
        Split a very tall image into overlapping strips.
        Used for images too large to send to the AI.
        """
        w, h = image.size
        strips = []
        overlap = 50
        y = 0
        while y < h:
            y2 = min(y + max_height, h)
            strip = image.crop((0, y, w, y2))
            strips.append((y, strip))
            y = y2 - overlap if y2 < h else y2
        return strips

    # ── AI Translation ────────────────────────────────────────────

    def _image_to_b64(self, pil_image, max_size=1600):
        """Convert PIL image to base64 data URI, resizing if needed."""
        w, h = pil_image.size
        if max(w, h) > max_size:
            scale = max_size / max(w, h)
            pil_image = pil_image.resize((int(w * scale), int(h * scale)), Image.LANCZOS)

        buf = io.BytesIO()
        pil_image.save(buf, format="PNG", optimize=True)
        return f"data:image/png;base64,{base64.b64encode(buf.getvalue()).decode()}"

    def _translate_image(self, pil_image, panel_info=None):
        """
        Send an image to the FreeModel API for OCR + translation.
        Returns structured translation text.
        """
        b64 = self._image_to_b64(pil_image)

        source_hint = f" from {self.source_lang}" if self.source_lang else ""
        panel_hint = f" (Panel {panel_info['id']})" if panel_info else ""

        prompt = (
            f"You are a professional manga/manhwa translator. Read the image{panel_hint} and translate ALL text "
            f"to {self.target_lang}. CRITICAL INSTRUCTIONS:\n\n"
            f"1. **DIALOGUES (speech bubbles, conversations)**: Translate NATURALLY and COLLOQUIALLY. "
            f"Use everyday spoken language, contractions, slang where appropriate. "
            f"Make it sound like real people talking, NOT a textbook or formal translation. "
            f"Don't translate literally — convey the MEANING and TONE naturally.\n\n"
            f"2. **NARRATIONS / DESCRIPTIONS / BOX TEXTS**: These can be slightly more formal/polished, "
            f"matching the original tone.\n\n"
            f"3. **SOUND EFFECTS (SFX, onomatopoeia)**: Do NOT translate them. Keep the original SFX exactly as-is. "
            f"Just leave them in their original form.\n\n"
            f"4. **CRITICAL**: Avoid AI-sounding, literal, or robotic translations. "
            f"No unnecessary words. No explanations. Just the natural translation. "
            f"Read each bubble in context and translate as a human would.\n\n"
            f"Return format:\n"
            f"For each speech bubble or text area, provide:\n"
            f"📍 [location description]: [translated text only]\n\n"
            f"If there are multiple bubbles, list them in reading order (top-to-bottom, left-to-right).\n"
            f"Return ONLY the translation. Nothing else."
        )

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url",
                         "image_url": {"url": b64, "detail": "high"}}
                    ]
                }],
                max_tokens=1024,
                temperature=0.1,
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            return f"[ERROR: {e}]"

    # ── Rendering ────────────────────────────────────────────────

    def _render_text_on_image(self, image, text_lines, panel):
        """
        Draw a white overlay + translated text inside the panel area.
        """
        draw = ImageDraw.Draw(image)

        # Try to load font with appropriate size for panel
        panel_w, panel_h = panel["w"], panel["h"]
        font_size = max(12, min(panel_h // 8, panel_w // 20))
        font_size = min(font_size, 48)

        try:
            font = ImageFont.truetype(self._font_path, font_size)
        except Exception:
            font = ImageFont.load_default()

        # Fill panel with white overlay (semi-transparent feel)
        margin = int(panel_w * 0.02)
        draw.rectangle(
            [panel["x"] + margin, panel["y"] + margin,
             panel["x"] + panel["w"] - margin, panel["y"] + panel["h"] - margin],
            fill=(255, 255, 255, 200)
        )

        # Split text into wrapped lines
        max_text_width = panel_w - 4 * margin
        all_lines = []
        for paragraph in text_lines.split("\n"):
            words = paragraph.split()
            line = ""
            for word in words:
                test = f"{line} {word}".strip()
                try:
                    bbox = font.getbbox(test)
                    tw = bbox[2] - bbox[0]
                except:
                    tw = len(test) * font_size * 0.6
                if tw <= max_text_width:
                    line = test
                else:
                    if line:
                        all_lines.append(line)
                    line = word
            if line:
                all_lines.append(line)

        # Calculate text block height
        try:
            line_h = int((font.getbbox("Ay")[3] - font.getbbox("Ay")[1]) * 1.3)
        except:
            line_h = font_size + 6

        total_h = len(all_lines) * line_h
        start_y = max(panel["y"] + margin,
                      panel["y"] + (panel["h"] - total_h) // 2)

        for line in all_lines:
            try:
                bbox = font.getbbox(line)
                tw = bbox[2] - bbox[0]
            except:
                tw = 0
            tx = panel["x"] + (panel["w"] - tw) // 2

            # Draw text with outline for readability
            for ox, oy in [(-1,-1),(-1,1),(1,-1),(1,1)]:
                draw.text((tx + ox, start_y + oy), line, fill="black", font=font)
            draw.text((tx, start_y), line, fill="black", font=font)
            start_y += line_h

    # ── Main Pipelines ───────────────────────────────────────────

    def translate_page_fast(self, image_input):
        """
        Fast mode: send entire image to AI, return structured translation text.
        Best for getting translations quickly without overlay rendering.
        """
        if isinstance(image_input, (str, Path)):
            image = Image.open(image_input).convert("RGB")
        else:
            image = image_input.convert("RGB")

        start = time.time()

        # For very tall images, split into strips
        w, h = image.size
        if h > 2000:
            strips = self._split_into_strips(image, max_height=1200)
            all_results = []
            for y_offset, strip in strips:
                result = self._translate_image(strip, panel_info={"id": f"strip_y{y_offset}"})
                all_results.append(f"── Strip at y={y_offset} ──\n{result}")
            result_text = "\n\n".join(all_results)
        else:
            result_text = self._translate_image(image)

        elapsed = time.time() - start
        print(f"[INFO] Fast translation done in {elapsed:.1f}s")

        return f"🌐 **ترجمه به {self.target_lang}**\n\n{result_text}"

    def translate_page(self, image_input, output_path=None):
        """
        Auto mode: detect panels → translate each → render overlay on image.
        """
        if isinstance(image_input, (str, Path)):
            image = Image.open(image_input).convert("RGB")
        else:
            image = image_input.convert("RGB")

        start = time.time()

        # Detect panels
        print("[INFO] Detecting panels...")
        panels = self.detect_panels(image)
        print(f"[INFO] Found {len(panels)} panels")

        # Translate each panel
        print("[INFO] Translating panels with AI...")
        translations = {}
        with ThreadPoolExecutor(max_workers=self.max_workers) as exe:
            futures = {}
            for panel in panels:
                crop = image.crop((panel["x"], panel["y"],
                                   panel["x"] + panel["w"],
                                   panel["y"] + panel["h"]))
                f = exe.submit(self._translate_image, crop, panel)
                futures[f] = panel

            for f in as_completed(futures):
                p = futures[f]
                try:
                    translations[p["id"]] = f.result()
                    print(f"  Panel {p['id']}: done")
                except Exception as e:
                    translations[p["id"]] = f"[Error: {e}]"
                    print(f"  Panel {p['id']}: ERROR {e}")

        # Render on image
        print("[INFO] Rendering translations...")
        for panel in panels:
            text = translations.get(panel["id"], "")
            if text and not text.startswith("[ERROR"):
                self._render_text_on_image(image, text, panel)

        elapsed = time.time() - start
        print(f"[INFO] Done in {elapsed:.1f}s")

        if output_path:
            image.save(output_path, quality=95)
            print(f"[INFO] Saved to {output_path}")

        # Also return the text
        full_text = "\n\n".join(
            f"📦 Panel {pid}:\n{translations.get(pid, '')}"
            for pid in sorted(translations.keys())
        )

        return image, full_text


# ── CLI ──────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("Usage: python core.py <image_path> [target_lang] [--fast]")
        print("  --fast  : text-only translation (no image overlay)")
        sys.exit(1)

    path = sys.argv[1]
    lang = sys.argv[2] if len(sys.argv) > 2 else "persian"
    fast = "--fast" in sys.argv

    t = MangaTranslator(target_lang=lang)
    if fast:
        print(t.translate_page_fast(path))
    else:
        out = Path(path).stem + f"_{lang}.png"
        img, text = t.translate_page(path, output_path=out)
        print(text)
        print(f"\n[DONE] Image saved: {out}")