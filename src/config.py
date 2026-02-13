"""Configuration for ISA scraper."""
import os
from pathlib import Path
from datetime import datetime

# Project paths
PROJECT_ROOT = Path(__file__).parent.parent
DATA_DIR = PROJECT_ROOT / "data"
DOWNLOADS_DIR = PROJECT_ROOT / "downloads"
DB_PATH = DATA_DIR / "isa.db"

# Ensure directories exist
DATA_DIR.mkdir(exist_ok=True)
DOWNLOADS_DIR.mkdir(exist_ok=True)

# Browser settings
HEADLESS = os.environ.get("ISA_HEADLESS", "false").lower() == "true"
SLOW_MO = int(os.environ.get("ISA_SLOW_MO", "100"))
TIMEOUT_MS = int(os.environ.get("ISA_TIMEOUT_MS", "60000"))

# Date filtering - only collect publications from this date onwards
DEFAULT_CUTOFF_DATE = os.environ.get("ISA_CUTOFF_DATE", "2025-10-01")

BASE_URL = "https://www.new.isa.gov.il"

# Pages to scrape: (name, category, url_path)
PAGES = [
    ("מבזקים", "מבזקים", "/nav-index/supervised-corporations/all-news-lobby-Corporations"),
    ("תחומים משפטיים לפי נושא", "משפטי", "/nav-index/supervised-corporations/Legal-areas-main"),
    ("תחומים משפטיים לפי סוג הפרסום", "משפטי", "/nav-index/supervised-corporations/Staf-Positions"),
    ("הודעות סגל - אגרות", "הודעות סגל", "/nav-index/supervised-corporations/Hodaot-Segal-Fees"),
    ("הודעות סגל - כללי", "הודעות סגל", "/nav-index/supervised-corporations/Hodaot-Segal-General"),
    ("הודעות סגל - ממשל תאגידי", "הודעות סגל", "/nav-index/supervised-corporations/Oner-Control"),
    ("הודעות סגל - מערכות אלקטרוניות", "הודעות סגל", "/nav-index/supervised-corporations/ElectronicSystems"),
    ("הודעות סגל - תשקיפים", "הודעות סגל", "/nav-index/supervised-corporations/taskif-azaot"),
    ("הודעות סגל - ועדת מו״פ", "הודעות סגל", "/nav-index/supervised-corporations/Mop-Committee"),
    ("תחומים חשבונאיים לפי נושא", "חשבונאי", "/nav-index/supervised-corporations/AccountingAreas"),
    ("תחומים חשבונאיים לפי סוג הפרסום", "חשבונאי", "/nav-index/supervised-corporations/AccountingCategories"),
]
