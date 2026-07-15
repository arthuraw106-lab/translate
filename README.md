# 🎌 Manga Translator AI

سرویس ترجمه زنده صفحات مانهوا / مانگا با هوش مصنوعی — عکس رو بده، ترجمه رو بگیر!

## 🚀 شروع سریع

```bash
# 1. سرویس رو شروع کن
cd /root/manga-translator
python3 service.py

# 2. برو به Web UI
# http://localhost:7865
```

## 📡 API Reference

### `POST /api/translate`
آپلود و ترجمه تصویر

| پارامتر | توضیحات |
|---------|---------|
| `file` | تصویر صفحه مانهوا (PNG/JPG/WEBP) |
| `target_lang` | زبان مقصد (پیش‌فرض: `persian`) |
| `source_lang` | زبان مبدأ (اختیاری، خودکار تشخیص داده میشه) |
| `mode` | `auto` = ترجمه روی تصویر | `fast` = فقط متن |

### `GET /api/languages`
لیست زبان‌های پشتیبانی شده

## 🌍 زبان‌های قابل ترجمه

`persian` `english` `korean` `japanese` `chinese` `arabic` `turkish`
`french` `german` `spanish` `russian` `hindi` `urdu` `indonesian`
`thai` `vietnamese` `italian` `portuguese` `dutch` `polish`

## 🤖 Telegram Bot

```bash
# تنظیم توکن (اختیاری — پیش‌فرض توکن آزمایشی)
export MANGA_BOT_TOKEN="your_bot_token_from_botfather"

# اجرا
python3 bot.py
```

## 🏗 معماری

```
manga-translator/
├── core.py       # موتور اصلی: تشخیص پنل → AI vision → ترجمه → رندر
├── service.py    # FastAPI Web Service + Web UI
├── bot.py        # Telegram Bot Integration
├── config.py     # تنظیمات (API key, ports, etc.)
├── start.sh      # اسکریپت شروع سرویس
└── requirements.txt
```

### نحوه کار:
1. **Panel Detection**: با Hough Transform خطوط جداکننده پنل‌ها رو پیدا می‌کنه
2. **AI Vision OCR + Translation**: هر پنل رو به FreeModel API (مدل gpt-5.5) می‌ده. AI متن رو می‌خونه و همزمان ترجمه می‌کنه
3. **Rendering**: متن ترجمه شده رو با فونت مناسب روی تصویر می‌نویسه

### دو حالت:
- **Auto Mode** 🎨: تشخیص پنل + ترجمه + نمایش روی تصویر
- **Fast Mode** 📝: کل تصویر به AI → دریافت متن ترجمه (سریع‌تر و دقیق‌تر)

## ⚙️ تنظیمات

ویرایش `config.py`:
- `FREEMODEL_API_KEY` — کلید API
- `FREEMODEL_MODEL` — مدل (پیش‌فرض `gpt-5.5`)
- `HOST` و `PORT` — آدرس سرویس