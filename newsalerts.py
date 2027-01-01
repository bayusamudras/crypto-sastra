#!/usr/bin/env python3
"""
Crypto Sastra - Peringatan Berita Proyek (tanpa dependensi)

Menyaring berita yang sudah dianalisis server.py menjadi daftar peringatan siap baca, gaya "peringatan berita besar":
  * hanya berita bertanggal segar (<= 48 jam), dari sumber berkredibilitas >= 60%, arah bukan netral, skor dampak >= 40
  * duplikat (proyek + arah + jenis kejadian sama) digabung: "3 sumber"
  * arah LONG (bullish) atau SHORT (bearish) hanya menunjukkan sisi yang diuntungkan/terancam oleh berita, bukan perintah
  * patokan harga: harga sekarang, reaksi harga sejak berita, stop / TP1 / TP2 (berita = perdagangan jangka pendek)
  * patokan waktu jual: jendela jual dari jenis kejadian (jam setelah berita) + aturan keluar lebih awal
Keluaran: newsalerts.json {generated_at, alerts[]}. Bahan riset, bukan nasihat keuangan.
"""
import re, time

HOUR = 3600
MAX_AGE_H, MIN_CRED, MIN_SCORE, MAX_ALERTS = 48, .6, 40, 8
STOP, TP1, TP2 = .08, .12, .25            # berita = jangka pendek: stop -8%, TP1 +12% (jual separuh), TP2 +25%
REACT = 1.5                                # % gerak harga yang dianggap "sudah bereaksi"

def _n(v, d=None):
    try: return float(v) if v is not None else d
    except (TypeError, ValueError): return d

def level(score):
    return "kuat" if score >= 70 else "waspada" if score >= 50 else "pantau"

def window(item, pub):
    """(jam_awal, jam_akhir) dari teks exit server.py: 'Jendela jual ideal: 6-96 jam setelah berita'."""
    m = re.search(r"(\d+)\s*-\s*(\d+)\s*jam", item.get("exit") or "")
    h0, h1 = (int(m.group(1)), int(m.group(2))) if m else (6, 72)
    return pub + h0 * HOUR, pub + h1 * HOUR, h0, h1

def fmt_px(v):
    return "-" if v is None else (f"${v:,.2f}" if v >= 1 else f"${v:.4g}")

def fmt_t(ts):
    return time.strftime("%d %b %H:%M", time.gmtime(ts + 7 * HOUR)) + " WIB"

def plan(side, px, ref0, w0, w1, now):
    """Rencana keluar. LONG: stop/TP dari harga sekarang. SHORT: level batal = kembali di atas harga sebelum berita."""
    if px is None: return None
    if side == "LONG":
        return {"entry": px, "stop": px * (1 - STOP), "tp1": px * (1 + TP1), "tp2": px * (1 + TP2), "sell_from": w0, "sell_until": w1,
                "rules": [f"Jual separuh di {fmt_px(px * (1 + TP1))} (+{TP1*100:.0f}%), sisanya di {fmt_px(px * (1 + TP2))} (+{TP2*100:.0f}%).",
                          f"Stop {fmt_px(px * (1 - STOP))} (-{STOP*100:.0f}%): keluar tanpa menunggu.",
                          f"Jendela jual: {fmt_t(w0)} sampai {fmt_t(w1)}. Bila TP belum tersentuh saat jendela berakhir, jual sisa posisi (efek berita sudah habis).",
                          "Keluar lebih awal bila berita dibantah pihak proyek/bursa, volume turun tajam, atau BTC turun lebih dari 5% dalam sehari."]}
    batal = ref0 if ref0 else px * 1.05
    return {"entry": None, "stop": batal, "tp1": None, "tp2": None, "sell_from": w0, "sell_until": w1,
            "rules": [f"Hindari membeli dan jangan tambah posisi sampai {fmt_t(w1)}.",
                      f"Bila sudah memegang: pertimbangkan kurangi posisi atau pasang stop ketat; tekanan paling kuat sampai {fmt_t(w0)}.",
                      f"Tekanan dianggap batal bila harga kembali di atas {fmt_px(batal)} (harga sebelum berita).",
                      "Kabar buruk yang ternyata tidak benar biasanya memantul cepat: cek sumber resmi dulu."]}

def reaction(side, px, p0):
    if px is None or not p0: return None, "harga sebelum berita tidak tercatat"
    mv = (px / p0 - 1) * 100; sgn = 1 if side == "LONG" else -1
    if mv * sgn >= REACT: st = "sudah bereaksi searah"
    elif mv * sgn <= -REACT: st = "bereaksi berlawanan"
    else: st = "belum bereaksi"
    return round(mv, 2), st

def build(items, prices=None, cands=None, now=None):
    now = int(now or time.time()); prices = prices or {}; cpx = {(c.get("symbol") or "").upper(): c.get("price") for c in cands or []}
    groups = {}
    for it in items or []:
        if it.get("demo") or it.get("direction") not in ("bullish", "bearish") or not it.get("projects"): continue
        if _n(it.get("credibility"), 0) < MIN_CRED or _n(it.get("score"), 0) < MIN_SCORE: continue
        pub = _n(it.get("published"), 0)
        if not pub or now - pub > MAX_AGE_H * HOUR or pub > now + 300: continue
        for sym in it["projects"][:2]:
            g = groups.setdefault((sym, it["direction"], it.get("event")), [])
            g.append(it)
    out = []
    for (sym, direction, event), its in groups.items():
        its.sort(key=lambda x: (-_n(x.get("score"), 0), -_n(x.get("published"), 0))); top = its[0]
        pub = max(_n(x.get("published"), 0) for x in its); side = "LONG" if direction == "bullish" else "SHORT"
        px = _n((prices.get(sym) or {}).get("usd")) or _n(cpx.get(sym)); p0 = _n((top.get("track") or {}).get("price0"))
        mv, rstate = reaction(side, px, p0); w0, w1, h0, h1 = window(top, pub)
        srcs = sorted({x.get("source") for x in its if x.get("source")})
        score = max(_n(x.get("score"), 0) for x in its) + min(10, 5 * (len(srcs) - 1))       # banyak sumber = lebih meyakinkan
        late = side == "LONG" and mv is not None and mv >= 8                                      # sudah naik jauh: jangan kejar
        out.append({"id": top.get("id"), "symbol": sym, "side": side, "event": event, "level": level(score), "score": round(score),
                    "title": top.get("title"), "url": top.get("url"), "sources": srcs, "n_sources": len(srcs), "published": pub,
                    "impact": top.get("impact"), "price": px, "price0": p0, "move_pct": mv, "reaction": rstate,
                    "late": late, "plan": plan(side, px, p0, w0, w1, now), "window_h": [h0, h1],
                    "related": [r.get("symbol") for r in (top.get("ripple") or []) if r.get("symbol") and r.get("symbol") != sym][:4], "expect": (top.get("predictions") or [])[:2],
                    "verify": (top.get("action") or [""])[0], "reasons": (top.get("reasons") or [])[:3],
                    "expired": now > w1})
    out = [a for a in out if not a["expired"]]
    out.sort(key=lambda a: -(a["score"] - (now - a["published"]) / HOUR * .4))
    return {"generated_at": now, "alerts": out[:MAX_ALERTS], "rule": f"berita <= {MAX_AGE_H} jam, kredibilitas >= {MIN_CRED*100:.0f}%, skor dampak >= {MIN_SCORE}; arah LONG/SHORT = sisi yang diuntungkan/terancam, bukan saran beli atau jual",
            "disclaimer": "Bahan riset, bukan nasihat keuangan."}

def run(load, dump, items=None, prices=None, now=None):
    hunt = load("hunt.json", None) or {}
    d = build(items if items is not None else (load("news.json", {}) or {}).get("items", []), prices, hunt.get("candidates"), now)
    dump("newsalerts.json", d); return d
