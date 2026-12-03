"""Dijalankan GitHub Actions: berita RSS → ringkasan Gemini → digest.json (diambil server TerminEL)."""
import json
import os
import sys
import time
from pathlib import Path

from cats import CATS, SKIP
from news_digest import build_digest

PLAN = [("saham", 2), ("makro", 1), ("global", 1), ("kripto", 1), ("komoditas", 1), ("any", 1)]

key = os.environ.get("GEMINI_API_KEY", "").strip()
if not key:
    sys.exit("Secret GEMINI_API_KEY belum diisi")
items, model = build_digest(CATS, SKIP.pattern, PLAN, key)
if len(items) < 4:
    sys.exit("ringkasan terlalu sedikit (%d); digest.json lama dibiarkan" % len(items))
Path("digest.json").write_text(json.dumps({"t": time.time(), "model": model, "items": items}, ensure_ascii=False, indent=1))
print("selesai: %d ringkasan via %s" % (len(items), model))
