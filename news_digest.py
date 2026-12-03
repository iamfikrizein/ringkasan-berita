#!/usr/bin/env python3
"""
Isi berita untuk feed harian Elvestment: RSS resmi media → teks artikel → ringkasan Gemini (kata-kata sendiri).

  from news_digest import build_digest
  items = build_digest(cats, skip_re, n_per_cat, gemini_key)   # list berita + ringkasan, atau [] bila gagal

Tidak menyalin paragraf artikel: teks artikel hanya dikirim ke Gemini sebagai bahan, keluaran berupa poin ringkas
dengan kata-kata sendiri. Poin yang ternyata menyalin ≥ 9 kata berurutan dari artikel dibuang.
"""
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime
import xml.etree.ElementTree as ET

import requests

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}
FEEDS = [
    ("CNBC Indonesia", "https://www.cnbcindonesia.com/market/rss"),
    ("CNBC Indonesia", "https://www.cnbcindonesia.com/news/rss"),
    ("CNBC Indonesia", "https://www.cnbcindonesia.com/tech/rss"),
    ("Antara", "https://www.antaranews.com/rss/ekonomi-bursa.xml"),
    ("Antara", "https://www.antaranews.com/rss/ekonomi.xml"),
    ("detikFinance", "https://finance.detik.com/rss"),
    ("CNN Indonesia", "https://www.cnnindonesia.com/ekonomi/rss"),
    ("Liputan6", "https://feed.liputan6.com/rss/bisnis"),
    ("Okezone", "https://sindikasi.okezone.com/index.php/rss/11/RSS2.0"),
    ("Republika", "https://www.republika.co.id/rss/ekonomi"),
]
GEMINI = "https://generativelanguage.googleapis.com/v1beta"


def _words(t):
    return set(w for w in re.findall(r"[a-z0-9]+", t.lower()) if len(w) > 3)


def _feed(pub, url):
    try:
        root = ET.fromstring(requests.get(url, headers=UA, timeout=12).content)
    except Exception:
        return []
    out = []
    for it in root.iter("item"):
        title = re.sub(r"\s+", " ", it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        try:
            ts = parsedate_to_datetime(it.findtext("pubDate")).timestamp()
        except Exception:
            ts = None
        if title and link.startswith("http") and ts:
            out.append({"title": title, "publisher": pub, "ts": ts, "link": link})
    return out


def pool():
    with ThreadPoolExecutor(6) as ex:
        res = list(ex.map(lambda f: _feed(*f), FEEDS))
    seen, out = set(), []
    for x in sorted((x for r in res for x in r), key=lambda x: -x["ts"]):
        if x["link"] not in seen:
            seen.add(x["link"]); out.append(x)
    return out


def article_text(url):
    import trafilatura
    try:
        html = requests.get(url, headers=UA, timeout=15).text
        t = trafilatura.extract(html, include_comments=False, include_tables=False) or ""
    except Exception:
        return ""
    t = re.sub(r"\n{2,}", "\n", t).strip()
    return t[:3500]


def pick(items, cats, skip_re, plan, now):
    """plan: [(kategori, jumlah), ...] → daftar berita terpilih (≤24 jam, tidak mirip satu sama lain)."""
    cat = {c[0]: c for c in cats}
    chosen, seen = [], []
    trusted = ("cnbc", "antara", "detik", "cnn")

    def score(x):
        return (1.0 if any(t in x["publisher"].lower() for t in trusted) else 0) - (now - x["ts"]) / 3600 / 6 \
            + (0.5 if re.search(r"\d", x["title"]) else 0)

    fresh = [x for x in items if now - x["ts"] < 86400 and not re.search(skip_re, x["title"], re.I)
             and not re.match(r"\s*(video|foto|infografis|live|tonton)\b", x["title"], re.I)]
    for key, n in plan:
        must = cat[key][4] if key in cat else "|".join("(?:%s)" % c[4] for c in cats)   # "any": kategori mana pun
        cand = sorted((x for x in fresh if re.search(must, x["title"], re.I)), key=score, reverse=True)
        got = 0
        for x in cand:
            w = _words(x["title"])
            if any(len(w & s) / max(1, min(len(w), len(s))) > 0.5 for s in seen):
                continue
            if any(x["link"] == c["link"] for c in chosen):
                continue
            x = dict(x, cat=key if key in cat else next((c[0] for c in cats if re.search(c[4], x["title"], re.I)), key))
            x["text"] = article_text(x["link"])
            if len(x["text"]) < 400:          # paywall/halaman kosong → cari berita lain
                continue
            seen.append(w); chosen.append(x); got += 1
            if got == n:
                break
    return chosen


def _models(key):
    """Model Gemini 'flash' yang tersedia untuk kunci ini, urut prioritas; yang berikutnya jadi cadangan saat penuh."""
    r = requests.get(f"{GEMINI}/models", headers={"x-goog-api-key": key}, params={"pageSize": 200}, timeout=20)
    if r.status_code != 200:
        raise RuntimeError(explain(r))
    names = [m["name"].split("/")[-1] for m in r.json().get("models", [])
             if "generateContent" in m.get("supportedGenerationMethods", [])]
    ok = [n for n in names if re.fullmatch(r"gemini-\d+(\.\d+)?-flash(-lite)?", n)]
    ver = lambda n: float(re.search(r"\d+(\.\d+)?", n).group())
    full = sorted((n for n in ok if not n.endswith("lite")), key=ver, reverse=True)[:3]
    lite = sorted((n for n in ok if n.endswith("lite")), key=ver, reverse=True)[:1]
    out = [n for n in ("gemini-flash-latest",) if n in names] + full + lite
    if not out:
        raise RuntimeError("tidak ada model Gemini flash untuk kunci ini")
    return out


PROMPT = """Kamu editor berita keuangan untuk akun Instagram edukasi investasi @elvestment (pembaca: investor ritel Indonesia).
Di bawah ada {n} artikel berita. Untuk TIAP artikel tulis ringkasan dengan KATA-KATA SENDIRI dalam Bahasa Indonesia:
- "poin": 4 kalimat pendek (maks 22 kata per kalimat), urut dari yang TERPENTING: apa yang terjadi, angka kunci, siapa/penyebab.
- "penting": 1 kalimat (maks 24 kata) kenapa berita ini relevan bagi investor/pasar.
Aturan:
- Jangan menyalin kalimat dari artikel; parafrasekan. Angka, nama, dan satuan harus persis sesuai artikel.
- Hanya fakta yang ada di artikel. Jangan menambah opini, prediksi harga, atau ajakan beli/jual.
- "penting" harus netral: jangan menilai suatu kebijakan/perusahaan "positif", "peluang luas", atau sejenisnya.
- Bila artikel tidak memuat cukup fakta, tulis poin seadanya tanpa mengarang.
Balas HANYA JSON: [{{"id": 1, "poin": ["...", "...", "...", "..."], "penting": "..."}}, ...]

{articles}"""


def _copied(sent, src, k=9):
    """True bila kalimat memuat ≥ k kata berurutan yang sama persis dengan artikel."""
    a = re.findall(r"\w+", sent.lower())
    s = " " + " ".join(re.findall(r"\w+", src.lower())) + " "
    return any((" " + " ".join(a[i:i + k]) + " ") in s for i in range(0, max(0, len(a) - k + 1)))


def _numbers_ok(sent, src):
    """Semua angka di kalimat harus ada di artikel/judul (pemisah desimal/ribuan diabaikan)."""
    nums = lambda t: set(re.sub(r"[.,]", "", n) for n in re.findall(r"\d+(?:[.,]\d+)*", t))
    return nums(sent) <= nums(src)


def explain(r):
    """Pesan galat Gemini yang bisa ditindaklanjuti."""
    try:
        msg = r.json()["error"]["message"]
    except Exception:
        msg = r.text
    msg = re.sub(r"\s+", " ", msg)[:140]
    if r.status_code == 402:
        return "kunci dari proyek Google prabayar yang saldonya habis (402); pakai kunci dari proyek tanpa billing (Free tier)"
    return f"Gemini menolak permintaan ({r.status_code}): {msg}"


BUSY = (404, 429, 500, 503)   # model penuh / kuota model habis / tidak tersedia → coba model berikutnya


def probe(key):
    """Uji satu permintaan kecil → (model, None, False) bila jalan; (None, pesan, sementara?) bila gagal."""
    r = None
    for model in _models(key):
        r = requests.post(f"{GEMINI}/models/{model}:generateContent", headers={"x-goog-api-key": key},
                          json={"contents": [{"role": "user", "parts": [{"text": "Balas: OK"}]}]}, timeout=60)
        if r.status_code == 200:
            return model, None, False
        if r.status_code not in BUSY:
            break
    return None, explain(r), r.status_code in (429, 500, 503)


def summarize(items, key):
    models = _models(key)
    arts = "\n\n".join(f"### ARTIKEL {i}\nJudul: {x['title']}\nMedia: {x['publisher']}\n{x['text']}"
                       for i, x in enumerate(items, 1))
    body = {"contents": [{"role": "user", "parts": [{"text": PROMPT.format(n=len(items), articles=arts)}]}],
            "generationConfig": {"temperature": 0.3, "responseMimeType": "application/json"}}
    last = None
    for attempt in range(2 * len(models)):
        model = models[attempt % len(models)]
        try:
            r = requests.post(f"{GEMINI}/models/{model}:generateContent", headers={"x-goog-api-key": key},
                              json=body, timeout=120)
            if r.status_code in BUSY:
                last = f"{model}: {explain(r)}"
                time.sleep(30 if attempt == len(models) - 1 else 3); continue
            r.raise_for_status()
            txt = "".join(p.get("text", "") for p in r.json()["candidates"][0]["content"]["parts"])
            data = json.loads(re.sub(r"^```(json)?|```$", "", txt.strip()).strip())
            break
        except requests.HTTPError:
            raise RuntimeError(explain(r))
        except Exception as e:
            last = f"{type(e).__name__}: {str(e)[:120]}"; time.sleep(5)
    else:
        raise RuntimeError(f"Gemini gagal: {last}")
    by = {int(d.get("id", 0)): d for d in data if isinstance(d, dict)}
    for i, x in enumerate(items, 1):
        d = by.get(i) or {}
        pts = [re.sub(r"\s+", " ", p).strip() for p in d.get("poin", []) if isinstance(p, str) and p.strip()]
        src = x["title"] + "\n" + x["text"]
        good = lambda t: not _copied(t, x["text"]) and _numbers_ok(t, src)
        x["poin"] = [p for p in pts if good(p)][:3]
        pen = re.sub(r"\s+", " ", str(d.get("penting") or "")).strip()
        x["penting"] = pen if pen and good(pen) else ""
    return [x for x in items if len(x["poin"]) >= 2], model


def build_digest(cats, skip_re, plan, key, log=print):
    now = time.time()
    items = pick(pool(), cats, skip_re, plan, now)
    log(f"[digest] {len(items)} artikel terbaca")
    if len(items) < 4:
        return [], None
    out, model = summarize(items, key)
    log(f"[digest] {len(out)} ringkasan via {model}")
    for x in out:
        x.pop("text", None)
    return out, model
