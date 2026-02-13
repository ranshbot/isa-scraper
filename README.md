# ISA Scraper - סורק פרסומי רשות ניירות ערך

סורק אוטומטי לפרסומים ממחלקת תאגידים ברשות ניירות ערך של ישראל.

## תכונות
- סריקת כל עמודי מחלקת תאגידים (מבזקים, הודעות סגל, תחומים משפטיים וחשבונאיים)
- שמירת מטא-דאטה ב-SQLite
- הורדת קבצי PDF עם דדופליקציה לפי SHA256
- תמיכה בהרצה תקופתית (cron)
- ברירת מחדל: 6 חודשים אחרונים

---

# ISA Scraper

Automated scraper for publications from the Corporations Department of the Israel Securities Authority (ISA).

## Features
- Scrapes all Corporations department pages (news, staff notices, legal & accounting areas)
- SQLite metadata storage
- PDF download with SHA256 deduplication
- Schedulable via cron
- Default: last 6 months

## Setup

```bash
pip install -r requirements.txt
playwright install chromium
```

## Usage

```bash
# Run full scrape
python -m src.scraper

# Headless mode
python -m src.scraper --headless

# Single page only (0-indexed)
python -m src.scraper --page 0
```

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `ISA_HEADLESS` | `false` | Run browser headless |
| `ISA_SLOW_MO` | `100` | Slow motion delay (ms) |
| `ISA_TIMEOUT_MS` | `60000` | Page load timeout |
| `ISA_MONTHS_BACK` | `6` | How many months back to scrape |

## Testing

```bash
pytest
```

## Project Structure

```
src/
├── config.py      # URLs, paths, settings
├── database.py    # SQLite operations
├── downloader.py  # File download + SHA256
└── scraper.py     # Main Playwright scraper
```

## License
MIT
