"""
Manga Translator - FastAPI Web Service
"""
import os
import json
import time
import shutil
import asyncio
from pathlib import Path
from typing import Optional
from concurrent.futures import ThreadPoolExecutor

from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Query
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

from core import MangaTranslator

try:
    from config import HOST, PORT
except ImportError:
    HOST = "0.0.0.0"
    PORT = 7865


app = FastAPI(
    title="Manga Translator AI",
    description="Translate manga/manhwa pages using AI vision",
    version="1.0.0"
)

# Store uploaded files and results
UPLOAD_DIR = Path("./uploads")
RESULT_DIR = Path("./results")
UPLOAD_DIR.mkdir(exist_ok=True)
RESULT_DIR.mkdir(exist_ok=True)

# Background executor for translation tasks
executor = ThreadPoolExecutor(max_workers=2)

# Active translator instances (cached)
translator_cache = {}


def get_translator(target_lang: str, source_lang: Optional[str] = None):
    """Get or create a translator instance for the given language."""
    cache_key = f"{target_lang}:{source_lang or 'auto'}"
    if cache_key not in translator_cache:
        translator_cache[cache_key] = MangaTranslator(
            target_lang=target_lang,
            source_lang=source_lang,
        )
    return translator_cache[cache_key]


def cleanup_old_files(max_age_hours=1):
    """Remove files older than max_age_hours."""
    now = time.time()
    for d in [UPLOAD_DIR, RESULT_DIR]:
        for f in d.iterdir():
            if f.is_file() and (now - f.stat().st_mtime) > max_age_hours * 3600:
                f.unlink()


# ── API Endpoints ─────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def index():
    """Web UI homepage."""
    return HTMLResponse(HTML_TEMPLATE)


@app.post("/api/translate")
async def translate(
    file: UploadFile = File(...),
    target_lang: str = Form("persian"),
    source_lang: Optional[str] = Form(None),
    mode: str = Form("auto"),
):
    """
    Upload and translate a manga page.

    Args:
        file: Image file (PNG, JPG, WEBP)
        target_lang: Target language (persian, english, korean, etc.)
        source_lang: Source language (optional, auto-detect if None)
        mode: 'auto' (bubble detection + in-place render) or 'fast' (text only)

    Returns:
        Translated image or text depending on mode
    """
    if not file.filename:
        raise HTTPException(400, "No file provided")

    # Validate file type
    ext = Path(file.filename).suffix.lower()
    if ext not in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
        raise HTTPException(400, "Unsupported file format. Use PNG, JPG, WEBP, or BMP")

    # Save uploaded file
    timestamp = int(time.time())
    file_id = f"{timestamp}_{os.urandom(4).hex()}"
    input_path = UPLOAD_DIR / f"{file_id}{ext}"

    with open(input_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    try:
        translator = get_translator(target_lang, source_lang)

        if mode == "fast":
            # Fast mode: return text only
            result_text = translator.translate_page_fast(str(input_path))
            return JSONResponse({
                "status": "success",
                "mode": "fast",
                "translation": result_text,
            })
        else:
            # Auto mode: return translated image
            output_path = RESULT_DIR / f"{file_id}_translated.png"
            img, _ = translator.translate_page(str(input_path), output_path=str(output_path))

            return JSONResponse({
                "status": "success",
                "mode": "auto",
                "translated_image": f"/api/result/{output_path.name}",
                "original_image": f"/api/result/{input_path.name}",
                "target_lang": target_lang,
            })

    except Exception as e:
        raise HTTPException(500, f"Translation failed: {str(e)}")

    finally:
        # Cleanup old files periodically
        cleanup_old_files()


@app.get("/api/languages")
async def list_languages():
    """List supported languages."""
    return JSONResponse({
        "languages": MangaTranslator.SUPPORTED_LANGUAGES,
        "default": "persian"
    })


@app.get("/api/result/{filename}")
async def get_result(filename: str):
    """Get uploaded/translated image file."""
    for d in [RESULT_DIR, UPLOAD_DIR]:
        path = d / filename
        if path.exists():
            return FileResponse(str(path))
    raise HTTPException(404, "File not found")


@app.get("/api/translate/text")
async def translate_text_get(
    file: str = Query(..., description="Path to an existing image file on the server"),
    target_lang: str = Query("persian"),
    source_lang: Optional[str] = Query(None),
    mode: str = Query("auto"),
):
    """
    Translate an image already on the server filesystem.
    Useful for testing with existing files.
    """
    img_path = Path(file)
    if not img_path.exists():
        raise HTTPException(404, f"File not found: {file}")

    try:
        translator = get_translator(target_lang, source_lang)

        if mode == "fast":
            result_text = translator.translate_page_fast(str(img_path))
            return JSONResponse({
                "status": "success",
                "mode": "fast",
                "translation": result_text,
            })
        else:
            file_id = img_path.stem
            output_path = RESULT_DIR / f"{file_id}_translated{img_path.suffix}"
            img, _ = translator.translate_page(str(img_path), output_path=str(output_path))

            return JSONResponse({
                "status": "success",
                "mode": "auto",
                "translated_image": f"/api/result/{output_path.name}",
                "target_lang": target_lang,
            })

    except Exception as e:
        raise HTTPException(500, f"Translation failed: {str(e)}")


# ── Web UI HTML ──────────────────────────────────────────────────

HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Manga Translator AI</title>
<style>
  :root {
    --primary: #6C5CE7;
    --bg: #0f0f1a;
    --card: #1a1a2e;
    --border: #2d2d4a;
    --text: #e0e0f0;
    --success: #00b894;
  }
  * { margin: 0; padding: 0; box-sizing: border-box; }
  body {
    font-family: system-ui, -apple-system, 'Segoe UI', sans-serif;
    background: var(--bg);
    color: var(--text);
    min-height: 100vh;
    direction: rtl;
  }
  .container { max-width: 960px; margin: 0 auto; padding: 20px; }
  header {
    text-align: center;
    padding: 40px 20px 30px;
    background: linear-gradient(135deg, var(--primary), #a855f7);
    border-radius: 16px;
    margin-bottom: 24px;
  }
  header h1 { font-size: 2em; color: #fff; margin-bottom: 8px; }
  header p { color: rgba(255,255,255,0.85); font-size: 1em; }
  .card {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 24px;
    margin-bottom: 20px;
  }
  .card h2 { margin-bottom: 16px; font-size: 1.2em; color: #a5b4fc; }
  label { display: block; margin-bottom: 6px; color: #a0a0c0; font-size: 0.9em; }
  select, input[type="file"] {
    width: 100%;
    padding: 10px 14px;
    background: #16213e;
    border: 1px solid var(--border);
    border-radius: 8px;
    color: var(--text);
    font-size: 0.95em;
    margin-bottom: 16px;
  }
  select option { background: #16213e; }
  .file-drop {
    border: 2px dashed var(--border);
    border-radius: 12px;
    padding: 40px;
    text-align: center;
    cursor: pointer;
    transition: all 0.3s;
    margin-bottom: 16px;
  }
  .file-drop:hover, .file-drop.dragover {
    border-color: var(--primary);
    background: rgba(108,92,231,0.08);
  }
  .file-drop.has-file {
    border-color: var(--success);
    background: rgba(0,184,148,0.06);
  }
  .file-drop .icon { font-size: 3em; margin-bottom: 10px; }
  .file-drop .text { color: #8080a0; }
  .file-drop .filename { color: var(--success); font-weight: 600; margin-top: 8px; }
  input[type="file"] { display: none; }
  .btn {
    width: 100%;
    padding: 14px;
    background: linear-gradient(135deg, var(--primary), #a855f7);
    color: #fff;
    border: none;
    border-radius: 10px;
    font-size: 1.1em;
    font-weight: 600;
    cursor: pointer;
    transition: opacity 0.2s;
  }
  .btn:hover { opacity: 0.9; }
  .btn:disabled {
    opacity: 0.5;
    cursor: not-allowed;
  }
  .mode-toggle {
    display: flex;
    gap: 10px;
    margin-bottom: 16px;
  }
  .mode-btn {
    flex: 1;
    padding: 10px;
    background: #16213e;
    border: 1px solid var(--border);
    border-radius: 8px;
    color: var(--text);
    cursor: pointer;
    text-align: center;
    transition: all 0.2s;
  }
  .mode-btn.active {
    background: var(--primary);
    border-color: var(--primary);
    color: #fff;
  }
  .mode-btn:hover { border-color: var(--primary); }
  #loading { display: none; text-align: center; padding: 40px; }
  .spinner {
    width: 48px; height: 48px;
    border: 4px solid var(--border);
    border-top-color: var(--primary);
    border-radius: 50%;
    animation: spin 0.8s linear infinite;
    margin: 0 auto 16px;
  }
  @keyframes spin { to { transform: rotate(360deg); } }
  #result { display: none; }
  #result img {
    max-width: 100%;
    border-radius: 8px;
    border: 1px solid var(--border);
    margin-top: 12px;
  }
  .result-actions {
    display: flex; gap: 10px; margin-top: 12px;
  }
  .result-actions a {
    flex: 1; padding: 10px; text-align: center;
    background: var(--primary); color: #fff;
    border-radius: 8px; text-decoration: none; font-weight: 500;
  }
  .result-actions a:hover { opacity: 0.9; }
  .translation-text {
    background: #16213e;
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 16px;
    margin-top: 12px;
    white-space: pre-wrap;
    direction: ltr;
    max-height: 500px;
    overflow-y: auto;
    font-family: 'Courier New', monospace;
    font-size: 0.9em;
    line-height: 1.6;
  }
  .error {
    color: #ff6b6b;
    background: rgba(255,107,107,0.1);
    border: 1px solid #ff6b6b;
    border-radius: 8px;
    padding: 12px;
    margin-top: 12px;
  }
  footer {
    text-align: center;
    padding: 20px;
    color: #606080;
    font-size: 0.85em;
  }
</style>
</head>
<body>
<div class="container">
  <header>
    <h1>🖼️ Manga Translator AI</h1>
    <p>تصویر صفحه مانهوا رو آپلود کن، ترجمه زنده با هوش مصنوعی دریافت کن</p>
  </header>

  <div class="card">
    <h2>📤 آپلود تصویر</h2>
    <label>زبان مبدأ (اختیاری — خودکار تشخیص داده میشه)</label>
    <select id="source-lang">
      <option value="">تشخیص خودکار</option>
      <option value="korean">کره‌ای (Korean)</option>
      <option value="japanese">ژاپنی (Japanese)</option>
      <option value="chinese">چینی (Chinese)</option>
      <option value="english">انگلیسی (English)</option>
    </select>

    <label>زبان مقصد</label>
    <select id="target-lang">
      <option value="persian">فارسی (Persian)</option>
      <option value="english">انگلیسی (English)</option>
      <option value="arabic">عربی (Arabic)</option>
      <option value="turkish">ترکی (Turkish)</option>
      <option value="korean">کره‌ای (Korean)</option>
      <option value="japanese">ژاپنی (Japanese)</option>
      <option value="chinese">چینی (Chinese)</option>
      <option value="french">فرانسوی (French)</option>
      <option value="german">آلمانی (German)</option>
      <option value="spanish">اسپانیایی (Spanish)</option>
      <option value="russian">روسی (Russian)</option>
      <option value="hindi">هندی (Hindi)</option>
      <option value="urdu">اردو (Urdu)</option>
      <option value="indonesian">اندونزیایی (Indonesian)</option>
      <option value="thai">تایلندی (Thai)</option>
      <option value="vietnamese">ویتنامی (Vietnamese)</option>
    </select>

    <label>حالت ترجمه</label>
    <div class="mode-toggle">
      <div class="mode-btn active" data-mode="auto" onclick="setMode('auto')">
        🎨 ترجمه روی تصویر
      </div>
      <div class="mode-btn" data-mode="fast" onclick="setMode('fast')">
        📝 فقط متن ترجمه
      </div>
    </div>

    <div class="file-drop" id="file-drop" onclick="document.getElementById('file-input').click()">
      <div class="icon">📄</div>
      <div class="text">تصویر صفحه مانهوا رو بکش اینجا یا کلیک کن</div>
      <div class="filename" id="filename"></div>
    </div>
    <input type="file" id="file-input" accept="image/*" onchange="onFileSelect(event)">

    <button class="btn" id="translate-btn" onclick="translateImage()" disabled>
      🚀 شروع ترجمه
    </button>
  </div>

  <div id="loading">
    <div class="spinner"></div>
    <p>در حال پردازش... متن‌ها استخراج و ترجمه میشن</p>
    <small style="color:#8080a0;">این فرآیند بسته به تعداد بادل‌ها چند ثانیه تا چند دقیقه طول میکشه</small>
  </div>

  <div id="result" class="card">
    <h2>✅ نتیجه ترجمه</h2>
    <div id="result-content"></div>
  </div>

  <footer>
    Manga Translator AI · Powered by FreeModel API & Hermes Agent
  </footer>
</div>

<script>
let currentMode = 'auto';
let selectedFile = null;

function setMode(mode) {
  currentMode = mode;
  document.querySelectorAll('.mode-btn').forEach(b => b.classList.toggle('active', b.dataset.mode === mode));
}

function onFileSelect(event) {
  selectedFile = event.target.files[0];
  if (selectedFile) {
    document.getElementById('filename').textContent = '✅ ' + selectedFile.name;
    document.getElementById('file-drop').classList.add('has-file');
    document.getElementById('translate-btn').disabled = false;
  }
}

async function translateImage() {
  if (!selectedFile) return;

  const btn = document.getElementById('translate-btn');
  btn.disabled = true;
  btn.textContent = '⏳ در حال ترجمه...';

  document.getElementById('loading').style.display = 'block';
  document.getElementById('result').style.display = 'none';

  const formData = new FormData();
  formData.append('file', selectedFile);
  formData.append('target_lang', document.getElementById('target-lang').value);
  formData.append('source_lang', document.getElementById('source-lang').value);
  formData.append('mode', currentMode);

  try {
    const resp = await fetch('/api/translate', { method: 'POST', body: formData });
    const data = await resp.json();

    if (data.status !== 'success') {
      throw new Error(data.detail || 'خطا در ترجمه');
    }

    const container = document.getElementById('result-content');

    if (data.mode === 'fast') {
      container.innerHTML = `
        <div class="translation-text">${escapeHtml(data.translation)}</div>
      `;
    } else {
      const imgUrl = data.translated_image;
      container.innerHTML = `
        <p>زبان مقصد: <strong>${data.target_lang}</strong></p>
        <img src="${imgUrl}" alt="تصویر ترجمه شده">
        <div class="result-actions">
          <a href="${imgUrl}" download="translated.png">📥 دانلود تصویر</a>
        </div>
      `;
    }

    document.getElementById('result').style.display = 'block';

  } catch (err) {
    const container = document.getElementById('result-content');
    container.innerHTML = `<div class="error">❌ ${escapeHtml(err.message)}</div>`;
    document.getElementById('result').style.display = 'block';
  }

  document.getElementById('loading').style.display = 'none';
  btn.disabled = false;
  btn.textContent = '🚀 شروع ترجمه';
}

function escapeHtml(text) {
  const div = document.createElement('div');
  div.textContent = text;
  return div.innerHTML;
}

// Drag & drop
const dropZone = document.getElementById('file-drop');
dropZone.addEventListener('dragover', (e) => {
  e.preventDefault();
  dropZone.classList.add('dragover');
});
dropZone.addEventListener('dragleave', () => {
  dropZone.classList.remove('dragover');
});
dropZone.addEventListener('drop', (e) => {
  e.preventDefault();
  dropZone.classList.remove('dragover');
  const files = e.dataTransfer.files;
  if (files.length > 0) {
    document.getElementById('file-input').files = files;
    selectedFile = files[0];
    document.getElementById('filename').textContent = '✅ ' + selectedFile.name;
    document.getElementById('file-drop').classList.add('has-file');
    document.getElementById('translate-btn').disabled = false;
  }
});
</script>
</body>
</html>"""


# ── Run ──────────────────────────────────────────────────────────

if __name__ == "__main__":
    print(f"🚀 Manga Translator AI Service")
    print(f"   Web UI: http://localhost:{PORT}")
    print(f"   API:    http://localhost:{PORT}/api/translate")
    print(f"   Docs:   http://localhost:{PORT}/docs")
    print()
    uvicorn.run(app, host=HOST, port=PORT)