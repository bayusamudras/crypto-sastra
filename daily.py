#!/usr/bin/env python3
"""
Crypto Sastra - Agen Riset Harian (tanpa dependensi)

Tiap hari (atau sekali jalan lewat CLI) agen ini menyusun daftar "koin potensial hari ini" dari data yang sudah
dikumpulkan Hunter, bukan dari tebakan:

  1. Skor harian = skor Hunter (40%) + keyakinan dewan agen (25%) + momentum hari ini (20%) + katalis berita 24 jam (15%)
  2. Veto: koin dengan veto dewan agen, penanda hantu/jebakan emisi, atau likuiditas tipis tidak pernah masuk daftar utama.
  3. Setiap pilihan membawa alasan, risiko, dan syarat batal (invalidasi) dalam bahasa Indonesia.
  4. Bila ada penyedia LLM, ringkasan pasar ditulis ulang oleh LLM; tanpa LLM dipakai ringkasan berbasis aturan.

Keluaran: daily.json {date, generated_at, market, picks[], avoid[], summary, method}
CLI   : python3 daily.py [--dir data] [--url https://raw.githubusercontent.com/<user>/<repo>/data/data] [--md]
Bahan riset, bukan nasihat keuangan.
"""
import json, os, sys, time, urllib.request
try: import curu
except Exception: curu = None
HERE = os.path.dirname(os.path.abspath(__file__))

def manual_community():
    try: return {k.upper(): v for k, v in json.load(open(os.path.join(HERE, "community.json"), encoding="utf-8")).get("coins", {}).items()}
    except Exception: return {}

WEIGHTS = {"hunter": .40, "conviction": .25, "momentum": .20, "news": .15}
TOP_N, AVOID_N = 5, 5
DAY = 86400

def _num(v, d=0.0):
    try: return float(v) if v is not None else d
    except (TypeError, ValueError): return d

def clamp(x, lo=0.0, hi=100.0): return max(lo, min(hi, x))

def momentum(c):
    """0-100. Volume relatif terhadap kapitalisasi + anomali volume + kecepatan TVL + harga 7 hari yang belum terlalu liar."""
    vol_mc = _num(c.get("vol_mc")); nar = c.get("narrative") or {}
    s = 40.0
    s += clamp(vol_mc * 100, 0, 30)                                   # 0..30: vol/MC 30% = penuh
    s += clamp(_num(nar.get("volume_anomaly")) / 4, 0, 15)           # anomali volume
    s += clamp(_num(nar.get("tvl_velocity")) / 2, -10, 10)           # TVL naik/turun
    ch7 = c.get("chg7")
    if ch7 is not None:
        if ch7 > 60: s -= 20                                          # sudah terbang: bukan awal gerakan
        elif ch7 > 30: s -= 8
        elif -15 <= ch7 <= 15: s += 5                                 # belum bergerak jauh
    if (c.get("sector") or {}).get("hot"): s += 5
    return round(clamp(s), 1)

def news_hits(c, items, now):
    """Berita 24 jam yang menyebut koin ini (lewat field projects atau simbol di judul). Mengembalikan (skor 0-100, daftar judul)."""
    sym = (c.get("symbol") or "").upper(); name = (c.get("name") or "").lower(); hit = []
    for it in items or []:
        if now - _num(it.get("published") or it.get("first_seen")) > DAY: continue
        proj = [str(p).upper() for p in (it.get("projects") or [])]
        title = (it.get("title") or "")
        t_up = " " + title.upper().replace("$", " ").replace(",", " ").replace(".", " ") + " "
        if sym in proj or (len(sym) >= 3 and f" {sym} " in t_up) or (len(name) >= 4 and name in title.lower()):
            hit.append(it)
    if not hit: return 0.0, []
    s = 30.0
    for it in hit:
        d = it.get("direction"); w = _num(it.get("credibility"), .5)
        if d == "naik": s += 25 * max(w, .3)
        elif d == "turun": s -= 30 * max(w, .3)
        else: s += 4
    return round(clamp(s), 1), [h.get("title", "")[:110] for h in hit[:3]]

def vetoed(c):
    cv = c.get("conviction") or {}; why = []
    if cv.get("veto"): why.append("veto dewan agen: " + "; ".join(str(x) for x in cv["veto"][:2]))
    if c.get("ghost"): why.append("proyek hantu (aktivitas/pendapatan tidak nyata)")
    q = c.get("quant") or {}
    if (q.get("emission") or {}).get("status") == "jebakan_emisi": why.append("jebakan emisi: yield didominasi token baru")
    if (q.get("tokenomics") or {}).get("elim"): why.append("tokenomics gugur (MC/FDV rendah tanpa jadwal unlock jelas)")
    dx = c.get("dex") or {}
    if dx and _num(dx.get("liq")) < 50e3: why.append("likuiditas DEX sangat tipis")
    return why

def score(c, items, now):
    hs = _num(c.get("score")); cv = _num((c.get("conviction") or {}).get("conviction"), hs)
    mo = momentum(c); nw, titles = news_hits(c, items, now)
    # tanpa berita bobotnya dialihkan ke Hunter agar koin tanpa berita tidak dihukum
    w = dict(WEIGHTS)
    if not titles: w["hunter"] += w.pop("news"); w["news"] = 0
    total = hs * w["hunter"] + cv * w["conviction"] + mo * w["momentum"] + nw * w["news"]
    return round(total, 1), {"hunter": round(hs), "conviction": round(cv), "momentum": mo, "news": nw}, titles

def reasons(c, parts, titles):
    out = []; q = c.get("quant") or {}; sec = c.get("sector") or {}; nar = c.get("narrative") or {}
    if (q.get("valuation") or {}).get("note"): out.append("Valuasi: " + q["valuation"]["note"])
    dv = q.get("divergence") or {}
    if dv.get("status") not in (None, "tidak"): out.append(f"Divergensi: aktivitas naik tetapi harga belum ikut (harga 30h {_num(dv.get('price_ch30')):+.1f}%).")
    if sec.get("tag") and sec.get("tvl_ch7") is not None: out.append(f"Sektor {sec['tag']}: TVL 7 hari {sec['tvl_ch7']:+.1f}%" + (" (sektor panas)" if sec.get("hot") else "") + ".")
    if nar.get("volume_anomaly"): out.append(f"Volume {nar['volume_anomaly']:.0f}% di atas biasanya.")
    if c.get("chg7") is not None: out.append(f"Harga 7 hari {c['chg7']:+.1f}%, 30 hari {_num(c.get('chg30')):+.1f}%.")
    if _num(c.get("rev30")) > 0: out.append(f"Pendapatan 30 hari ${_num(c['rev30'])/1e6:.2f} jt (P/F {_num(c.get('pf')):.1f}x).")
    for t in titles[:2]: out.append("Berita 24 jam: " + t)
    return out[:6]

def risks(c):
    r = list(c.get("risks") or [])[:3]; cv = c.get("conviction") or {}
    if _num(cv.get("coverage"), 1) < .6: r.append(f"Cakupan data dewan agen hanya {_num(cv.get('coverage'))*100:.0f}%: keyakinan belum terverifikasi penuh.")
    if c.get("viral"): r.append("Sudah viral: risiko membeli di puncak perhatian.")
    if not c.get("dex"): r.append("Belum terverifikasi punya pool DEX/kontrak: cek manual sebelum apa pun.")
    return r[:5]

def invalidation(c):
    p = _num(c.get("price"))
    out = ["Batal bila kontrak/likuiditas gagal verifikasi manual.", "Batal bila volume harian turun di bawah 50% rata-rata 7 hari."]
    if p: out.insert(0, f"Batal bila harga menutup di bawah ${p*.85:.4g} (-15% dari ${p:.4g}).")
    return out

def market_view(prices, hunt):
    m = {}
    for sym in ("BTC", "ETH", "SOL"):
        v = (prices or {}).get(sym) or (prices or {}).get(sym.lower())
        if isinstance(v, dict): m[sym] = {"price": v.get("price") or v.get("usd"), "chg24": v.get("chg24") or v.get("usd_24h_change")}
    secs = sorted([s for s in (hunt.get("sectors") or []) if s.get("tvl_ch7") is not None], key=lambda s: -s["tvl_ch7"])
    m["sectors_up"] = [{"tag": s["tag"], "tvl_ch7": round(s["tvl_ch7"], 1)} for s in secs[:3]]
    m["sectors_down"] = [{"tag": s["tag"], "tvl_ch7": round(s["tvl_ch7"], 1)} for s in secs[-2:] if s["tvl_ch7"] < 0]
    return m

def rule_summary(picks, avoid, market):
    if not picks: return "Hari ini tidak ada koin yang lolos semua saringan dan veto. Tidak masuk posisi juga keputusan yang sah."
    top = ", ".join("$" + p["symbol"] for p in picks[:3])
    up = ", ".join(s["tag"] for s in market.get("sectors_up", [])[:2]) or "tidak jelas"
    return (f"Kandidat terkuat hari ini: {top}. Sektor dengan aliran dana tercepat: {up}. "
            f"{len(avoid)} koin sengaja dikeluarkan karena veto atau skor harian rendah. "
            "Daftar ini bahan riset untuk diverifikasi sendiri (kontrak, likuiditas, jadwal unlock) sebelum bertindak.")

def llm_summary(picks, market, llm_call):
    if not llm_call or not picks: return None
    brief = [{"symbol": p["symbol"], "skor": p["daily_score"], "alasan": p["why"][:3], "risiko": p["risks"][:2]} for p in picks]
    prompt = ("Tulis ringkasan riset kripto harian maksimal 120 kata dalam bahasa Indonesia, nada netral, tanpa janji keuntungan. "
              "Gunakan HANYA data berikut, jangan menambah fakta baru. Akhiri dengan satu kalimat risiko utama.\n" + json.dumps({"pasar": market, "pilihan": brief}, ensure_ascii=False))
    try:
        r = llm_call([{"role": "user", "content": prompt}], max_tokens=500)
        txt = "".join(b.get("text", "") for b in (r.get("content") or []) if isinstance(b, dict)) if isinstance(r, dict) else str(r)
        return txt.strip() or None
    except Exception as e:
        print("ringkasan LLM gagal:", str(e)[:100]); return None

def build(hunt, news_items=None, prices=None, now=None, llm_call=None, community=None):
    now = int(now or time.time()); cands = (hunt or {}).get("candidates") or []
    community = manual_community() if community is None else community
    rows, avoid = [], []
    for c in cands:
        tot, parts, titles = score(c, news_items, now); veto = vetoed(c)
        row = {"id": c.get("id"), "symbol": c.get("symbol"), "name": c.get("name"), "price": c.get("price"), "mc": c.get("mc"),
               "sector": (c.get("sector") or {}).get("tag"), "daily_score": tot, "parts": parts, "tier": c.get("tier"),
               "verdict": (c.get("conviction") or {}).get("verdict"), "links": c.get("links") or {}}
        if veto: row["why"] = veto; avoid.append(row); continue
        if curu: row["curu"] = curu.analyze(c, community, now)
        row["why"] = reasons(c, parts, titles); row["risks"] = risks(c); row["invalidation"] = invalidation(c); row["news"] = titles
        rows.append(row)
    rows.sort(key=lambda r: -r["daily_score"])
    # koin yang lolos veto tetapi skor harian < 45 tidak dipromosikan
    picks = [r for r in rows if r["daily_score"] >= 45][:TOP_N]
    avoid += [r for r in rows if r["daily_score"] < 45][:AVOID_N]
    avoid = sorted(avoid, key=lambda r: r["daily_score"])[:AVOID_N] if len(avoid) > AVOID_N else avoid
    curu_picks = sorted([r for r in rows if (r.get("curu") or {}).get("score") is not None], key=lambda r: -r["curu"]["score"])[:TOP_N]
    market = market_view(prices, hunt or {})
    stale_h = round((now - _num((hunt or {}).get("generated_at"), now)) / 3600, 1)
    summary = llm_summary(picks, market, llm_call) or rule_summary(picks, avoid, market)
    return {"date": time.strftime("%Y-%m-%d", time.gmtime(now + 7 * 3600)), "generated_at": now, "hunt_age_hours": stale_h,
            "market": market, "picks": picks, "curu_picks": curu_picks, "avoid": avoid, "summary": summary,
            "method": "skor harian = Hunter 40% + keyakinan agen 25% + momentum 20% + berita 24 jam 15%; veto menyingkirkan koin sebelum diranking",
            "checked": len(cands), "disclaimer": "Bahan riset, bukan nasihat keuangan."}

def to_markdown(d):
    L = [f"# Riset kripto potensial {d['date']} (WIB)", "", d["summary"], ""]
    if d["hunt_age_hours"] > 3: L += [f"> Peringatan: data Hunter berumur {d['hunt_age_hours']} jam.", ""]
    for i, p in enumerate(d["picks"], 1):
        L += [f"## {i}. ${p['symbol']} ({p['name']}) skor {p['daily_score']}", f"Sektor: {p.get('sector') or '-'} · verdict dewan: {p.get('verdict') or '-'} · bagian: {p['parts']}", "**Alasan**"]
        L += [f"- {x}" for x in p["why"]] + ["**Risiko**"] + [f"- {x}" for x in p["risks"]] + ["**Batal bila**"] + [f"- {x}" for x in p["invalidation"]] + [""]
    if d.get("curu_picks"):
        L += ["## Strategi CURU (Community, User, Revenue, Utility)"]
        for p in d["curu_picks"]:
            c = p["curu"]; L.append(f"- ${p['symbol']} CURU {c['score']} ({c['status']}): " + " · ".join(f"{k} {v['score'] if v['score'] is not None else 'n/a'}" for k, v in c["pillars"].items()))
        L += ["_C tidak terukur bila radar sosial tidak terjangkau dan community.json kosong; U memakai proksi._", ""]
    if d["avoid"]:
        L += ["## Dihindari hari ini"] + [f"- ${a['symbol']}: {'; '.join(a['why'][:2]) if a.get('why') else 'skor harian rendah'}" for a in d["avoid"]]
    L += ["", f"_{d['disclaimer']} Metode: {d['method']}._"]
    return "\n".join(L)

def _fetch(base, name):
    req = urllib.request.Request(base.rstrip("/") + "/" + name, headers={"User-Agent": "CryptoSastra/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r: return json.loads(r.read())

def _read(src, name, default=None):
    try:
        if src.startswith("http"): return _fetch(src, name)
        return json.load(open(os.path.join(src, name), encoding="utf-8"))
    except Exception as e:
        print(f"tidak bisa membaca {name}:", str(e)[:80]); return default

def run(load, dump, news=None, prices=None, llm_call=None, now=None):
    """Dipanggil dari server.once(): bangun daily.json bila hunt.json lebih baru dari daily.json."""
    hunt = load("hunt.json", None)
    if not hunt or not hunt.get("candidates"): return None
    prev = load("daily.json", None)
    if prev and prev.get("hunt_gen") == hunt.get("generated_at"): return prev
    d = build(hunt, news if news is not None else (load("news.json", {}) or {}).get("items", []), prices, now, llm_call)
    d["hunt_gen"] = hunt.get("generated_at"); dump("daily.json", d); return d

def tick(load, dump, send, now=None):
    """Dipanggil tiap siklus: kirim riset harian bila belum terkirim hari ini (WIB)."""
    return announce(load("daily.json", None), load, dump, send, now)

def announce(d, load, dump, send, now=None, hour_wib=7):
    """Kirim ringkasan sekali per tanggal WIB, mulai jam hour_wib. Gagal kirim tidak menandai terkirim, jadi dicoba lagi siklus berikutnya."""
    now = int(now or time.time()); wib = time.gmtime(now + 7 * 3600)
    if wib.tm_hour < hour_wib or not d or not d.get("picks"): return False
    st = load("daily_sent.json", {}) or {}
    if st.get("date") == d["date"]: return False
    top = "; ".join(f"${p['symbol']} (skor {p['daily_score']})" for p in d["picks"][:5])
    text = f"{d['summary']}\nPilihan: {top}"
    ev = {"type": "RISET", "symbol": "HARI INI", "text": text, "links": [], "ticket": "Detail alasan, risiko, dan syarat batal ada di situs (bagian Riset hari ini)."}
    ok = send(ev)
    if ok: dump("daily_sent.json", {"date": d["date"], "t": now, "channels": ok}); return True
    return False

def main(argv):
    src = "data"; md = "--md" in argv
    if "--dir" in argv: src = argv[argv.index("--dir") + 1]
    if "--url" in argv: src = argv[argv.index("--url") + 1]
    hunt = _read(src, "hunt.json")
    if not hunt: print("hunt.json tidak tersedia"); return 1
    items = (_read(src, "news.json", {}) or {}).get("items", [])
    try:
        import llm; call = llm.default()
    except Exception: call = None
    d = build(hunt, items, _read(src, "prices.json", {}), llm_call=call)
    print(to_markdown(d) if md else json.dumps(d, ensure_ascii=False, indent=1))
    return 0

if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
