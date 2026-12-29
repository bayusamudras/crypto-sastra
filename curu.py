#!/usr/bin/env python3
"""
Crypto Sastra - Strategi CURU (tanpa dependensi)

Empat pilar, masing-masing 0-100, atau None bila datanya memang tidak ada (tidak pernah ditebak):
  C  Community : komunitas tumbuh? sumber: kecepatan sosial (narasi), radar Reddit/X (bila terjangkau), aktivitas developer,
                 dan catatan manual di community.json (anggota, pertumbuhan 30 hari). Tanpa satu pun sumber -> None.
  U  User      : pemakaian nyata. DAU/alamat aktif gratis tidak tersedia, jadi dipakai PROKSI: fee 7 hari vs rata-rata 30 hari,
                 kecepatan TVL, anomali volume. Selalu ditandai proksi.
  R  Revenue   : pendapatan protokol 30 hari, pertumbuhan fee, valuasi P/F, aliran ke holder (buyback/payout).
  U  Utility   : fungsi nyata: TVL, sektor aktif (bukan usang), efisiensi MC/TVL, jumlah chain, sektor sedang panas.
Skor CURU = rata-rata pilar yang terukur; wajib >= 3 pilar terukur agar dihitung, selain itu status "data kurang".
community.json: {"coins": {"SYM": {"as_of": "2026-12-29", "growth_30d_pct": 12, "members": 54000, "note": "..."}}} (berlaku 21 hari)
Bahan riset, bukan nasihat keuangan.
"""
import time

def _n(v):
    try: return None if v is None else float(v)
    except (TypeError, ValueError): return None
def cl(x, lo=0.0, hi=100.0): return max(lo, min(hi, x))
MANUAL_TTL = 21 * 86400

def _asof(s):
    try: return time.mktime(time.strptime(str(s)[:10], "%Y-%m-%d"))
    except Exception: return None

def community(c, manual=None, now=None):
    now = now or time.time(); parts = []; notes = []
    nar = c.get("narrative") or {}; buzz = c.get("buzz") or {}
    live = (_n(buzz.get("weight")) or 0) > 0          # tanpa data sosial, social_velocity hanya artefak (rasio 1,0 = 30), jangan dipakai
    sv = _n(nar.get("social_velocity"))
    if live and sv is not None: parts.append(cl(sv)); notes.append(f"kecepatan sosial {sv:.0f}/100")
    if live and buzz.get("sent") is not None:
        parts.append(cl(50 + 50 * _n(buzz["sent"]))); notes.append(f"sentimen Reddit/X {buzz['sent']}")
    dv = _n(nar.get("dev_activity"))
    if dv is not None: parts.append(cl(40 + dv)); notes.append(f"aktivitas developer {dv:+.0f}")
    m = (manual or {}).get((c.get("symbol") or "").upper())
    if m:
        t = _asof(m.get("as_of"))
        if t and now - t <= MANUAL_TTL:
            g = _n(m.get("growth_30d_pct"))
            if g is not None: parts.append(cl(50 + g * 2)); notes.append(f"komunitas {g:+.0f}% dalam 30 hari (manual {m.get('as_of')})")
            if m.get("note"): notes.append(str(m["note"])[:100])
        else: notes.append("catatan komunitas manual kedaluwarsa")
    if not parts: return None, "tidak terukur: radar sosial tidak terjangkau dan belum ada catatan di community.json", False
    return round(sum(parts) / len(parts), 1), "; ".join(notes), False

def user(c):
    parts = []; notes = []; f = c.get("fundamental") or {}; nar = c.get("narrative") or {}
    us = _n(f.get("usage"))
    if us is not None: parts.append(us); notes.append("pemakaian (fee 7h vs 30h) " + f"{us:.0f}/100")
    tv = _n(nar.get("tvl_velocity"))
    if tv is not None: parts.append(cl(50 + tv * 1.5)); notes.append(f"kecepatan TVL {tv:+.1f}")
    va = _n(nar.get("volume_anomaly"))
    if va is not None: parts.append(cl(40 + va * .6)); notes.append(f"volume {va:.0f}% di atas biasa")
    if not parts: return None, "tidak terukur: tanpa data fee/TVL/volume", True
    return round(sum(parts) / len(parts), 1), "proksi: " + "; ".join(notes) + " (alamat aktif/DAU tidak tersedia gratis)", True

def revenue(c):
    rev = _n(c.get("rev30")); q = c.get("quant") or {}
    if rev is None and _n(c.get("fees30")) is None: return None, "tidak terukur: tanpa data pendapatan/fee dari DefiLlama", False
    if not rev: return 10.0, "tidak ada pendapatan protokol 30 hari", False
    s = 45.0; notes = [f"pendapatan 30 hari ${rev/1e6:.2f} jt"]
    fg = _n((q.get("divergence") or {}).get("fee_growth"))
    if fg is not None: s += cl(fg * 40, -15, 20); notes.append(f"fee {fg*100:+.0f}% vs 30 hari sebelumnya")
    pf = _n(c.get("pf"))
    if pf is not None:
        s += 20 if pf <= 5 else 12 if pf <= 15 else 3 if pf <= 30 else -10; notes.append(f"P/F {pf:.1f}x")
    pay = _n(c.get("payout")) or 0
    if pay >= .3 or c.get("buyback"): s += 10; notes.append("sebagian aliran ke holder")
    return round(cl(s), 1), "; ".join(notes), False

def utility(c):
    tvl = _n(c.get("tvl")); sec = c.get("sector") or {}; has = tvl is not None or sec.get("tag") or c.get("category")
    if not has: return None, "tidak terukur: tanpa TVL, sektor, atau kategori", False
    s = 35.0; notes = []
    if sec.get("tag") or c.get("category"): s += 8; notes.append("sektor " + str(sec.get("tag") or c.get("category")))
    if tvl:
        s += 20 if tvl >= 100e6 else 12 if tvl >= 10e6 else 4; notes.append(f"TVL ${tvl/1e6:.0f} jt")
        mt = _n(c.get("mc_tvl"))
        if mt is not None and mt < 1: s += 10; notes.append(f"MC/TVL {mt:.2f}")
    if sec.get("legacy"): s -= 25; notes.append("sektor usang")
    if sec.get("hot"): s += 10; notes.append("sektor sedang panas")
    ch = c.get("chains"); n = len(ch) if isinstance(ch, list) else None
    if n and n >= 3: s += 5; notes.append(f"{n} chain")
    return round(cl(s), 1), "; ".join(notes), False

def analyze(c, manual=None, now=None):
    pillars = {}
    for k, (name, fn) in {"C": ("Community", lambda: community(c, manual, now)), "U": ("User", lambda: user(c)),
                          "R": ("Revenue", lambda: revenue(c)), "T": ("Utility", lambda: utility(c))}.items():
        s, note, proxy = fn(); pillars[k] = {"name": name, "score": s, "note": note, "proxy": proxy}
    known = [p["score"] for p in pillars.values() if p["score"] is not None]
    if len(known) < 3: status, total = "data_kurang", None
    else:
        total = round(sum(known) / len(known), 1)
        status = "kuat" if total >= 65 and min(known) >= 40 else "cukup" if total >= 50 else "lemah"
    weak = [p["name"] for p in pillars.values() if p["score"] is not None and p["score"] < 40]
    return {"score": total, "status": status, "pillars": pillars, "known": len(known), "weak": weak}
