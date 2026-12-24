import urllib.request, urllib.parse, json, re, sqlite3, time
from pathlib import Path
OLLAMA = "http://localhost:11434/api/generate"
OUT_DIR = Path(r"C:\Users\serg111\Desktop\AI_Projects_Hub\1_DealRadar_Adaptive_Ranking")
DB_PATH = OUT_DIR / "dealradar.db"
REPORT_MD = OUT_DIR / "TOP_DEALS_REPORT.md"
QUERIES = ["rtx-3090", "rtx-4070", "ryzen-9-5900x", "samsung-s24"]
def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("CREATE TABLE IF NOT EXISTS deals (url TEXT PRIMARY KEY, title TEXT, price TEXT, score INTEGER, reason TEXT, ts DATETIME DEFAULT CURRENT_TIMESTAMP)")
    conn.commit()
    return conn
def fetch_olx(slug):
    url = f"https://olx.ua{urllib.parse.quote(slug)}/"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
    try:
        html = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", errors="ignore")
        links = re.findall(r'href="(/d/uk/obyavlenie/[^"]+)"', html)
        items = []
        for l in dict.fromkeys(links):
            full = "https://olx.ua" + l
            title = l.split("/")[-1].replace(".html", "").replace("-", " ")
            items.append((full, title))
        return items[:12]
    except Exception:
        return []
def ai_rank_deal(title):
    prompt = f"Оцени привлекательность лота на вторичном рынке Украины (от 1 до 100) для перепродажи или апгрейда ПК: '{title}'. Верни ТОЛЬКО JSON: {{\"score\": 85, \"reason\": \"кратко почему\"}}"
    payload = json.dumps({"model": "sabrina-2027:latest", "prompt": prompt, "stream": False, "keep_alive": 0}).encode("utf-8")
    try:
        req = urllib.request.Request(OLLAMA, data=payload, headers={"Content-Type": "application/json"})
        raw = json.loads(urllib.request.urlopen(req, timeout=30).read().decode("utf-8")).get("response", "")
        s, e = raw.find("{"), raw.rfind("}") + 1
        data = json.loads(raw[s:e])
        return int(data.get("score", 50)), str(data.get("reason", ""))
    except Exception:
        return 50, "Авто-оценка"
def scan_all():
    conn = init_db()
    new_hits = []
    for q in QUERIES:
        for url, title in fetch_olx(q):
            if conn.execute("SELECT 1 FROM deals WHERE url=?", (url,)).fetchone():
                continue
            score, reason = ai_rank_deal(title)
            conn.execute("INSERT INTO deals (url, title, price, score, reason) VALUES (?, ?, ?, ?, ?)", (url, title, "OLX UA", score, reason))
            conn.commit()
            if score >= 75:
                new_hits.append((score, title, reason, url))
            time.sleep(1)
    top = conn.execute("SELECT score, title, reason, url FROM deals ORDER BY score DESC LIMIT 25").fetchall()
    lines = ["# 📊 DEALRADAR ADAPTIVE RANKING - ТОП ЛОТОВ (OLX UA)\n"]
    for sc, tl, rs, u in top:
        lines.append(f"* **[{sc}/100]** [{tl}]({u}) - _{rs}_")
    REPORT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(f"[ГОТОВО] Проанализировано лотов: {len(top)}. Отчёт сохранён: {REPORT_MD}")
if __name__ == "__main__":
    scan_all()