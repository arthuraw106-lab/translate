"""
Manga Translator Configuration
"""
import os

# FreeModel API — Set via environment variable FREEMODEL_API_KEY
FREEMODEL_API_KEY = os.environ.get("FREEMODEL_API_KEY", "")
FREEMODEL_BASE_URL = "https://api.freemodel.dev/v1"
FREEMODEL_MODEL = "gpt-5.5"

# Server
HOST = "0.0.0.0"
PORT = 7865

# Font paths
FONT_REGULAR = "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"
FONT_ARABIC = "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf"
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

# Max bubble image dimension sent to API (pixels)
MAX_BUBBLE_SIZE = 512

# Max bubble area as fraction of total image
MAX_BUBBLE_AREA_FRAC = 0.4
MIN_BUBBLE_AREA = 500