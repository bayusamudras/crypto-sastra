import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import daily
NOW = 1_800_000_000
def cand(sym="AAA", score=70, conv=70, **k):
    c = {"id": sym.lower(), "symbol": sym, "name": sym + " Protocol", "price": 1.0, "score": score, "vol_mc": .2, "chg7": 5, "chg30": 10,
         "conviction": {"conviction": conv, "veto": [], "coverage": .9, "verdict": "PANTAU"}, "narrative": {"volume_anomaly": 40, "tvl_velocity": 10},
         "sector": {"tag": "DEX", "tvl_ch7": 4, "hot": True}, "quant": {}, "risks": [], "dex": {"liq": 900e3}}
    c.update(k); return c
def hunt(*cs): return {"generated_at": NOW - 600, "candidates": list(cs), "sectors": [{"tag": "DEX", "tvl_ch7": 4}, {"tag": "Bridge", "tvl_ch7": -3}]}
def test_ranking_and_veto():
    d = daily.build(hunt(cand("GOOD", 80, 80), cand("MID", 60, 60), cand("BAD", 95, 95, ghost=True),
                         cand("VETO", 90, 90, conviction={"conviction": 90, "veto": ["kontrak bisa mint"], "coverage": 1})), [], {}, NOW)
    assert [p["symbol"] for p in d["picks"]] == ["GOOD", "MID"]
    assert {a["symbol"] for a in d["avoid"]} == {"BAD", "VETO"}
    assert all(p["invalidation"] and p["risks"] is not None for p in d["picks"])
def test_news_moves_score_and_overheated_penalized():
    items = [{"title": "AAA partners with big bank", "projects": ["AAA"], "direction": "naik", "credibility": .9, "published": NOW - 3600}]
    base = daily.build(hunt(cand("AAA")), [], {}, NOW)["picks"][0]["daily_score"]
    news = daily.build(hunt(cand("AAA")), items, {}, NOW)["picks"][0]
    assert news["news"] and news["daily_score"] != base
    assert daily.momentum(cand(chg7=120)) < daily.momentum(cand(chg7=5))
    old = [dict(items[0], published=NOW - 3 * 86400)]
    assert not daily.build(hunt(cand("AAA")), old, {}, NOW)["picks"][0]["news"]
def test_empty_and_run_caches():
    d = daily.build(hunt(cand("LOW", 20, 20)), [], {}, NOW); assert d["picks"] == [] and "tidak ada" in d["summary"].lower()
    files = {"hunt.json": hunt(cand("AAA")), "news.json": {"items": []}}
    out = daily.run(lambda n, dflt: files.get(n, dflt), lambda n, o: files.__setitem__(n, o), now=NOW)
    assert files["daily.json"]["picks"] and out["hunt_gen"] == NOW - 600
    files["daily.json"]["marker"] = 1; daily.run(lambda n, dflt: files.get(n, dflt), lambda n, o: files.__setitem__(n, o), now=NOW + 5)
    assert files["daily.json"].get("marker") == 1
def test_markdown_renders():
    assert "## 1. $AAA" in daily.to_markdown(daily.build(hunt(cand("AAA")), [], {}, NOW))
def test_announce_once_per_day_after_morning():
    d = daily.build(hunt(cand("AAA")), [], {}, NOW); sent = []; files = {}
    ld = lambda n, x: files.get(n, x); dp = lambda n, o: files.__setitem__(n, o); send = lambda e: sent.append(e) or ["ntfy"]
    early = NOW - (NOW + 7 * 3600) % 86400 + 3600      # 01:00 WIB
    assert not daily.announce(d, ld, dp, send, early) and not sent
    late = early + 8 * 3600                              # 09:00 WIB
    assert daily.announce(d, ld, dp, send, late) and not daily.announce(d, ld, dp, send, late + 600) and len(sent) == 1
    files.clear(); assert not daily.announce(d, ld, dp, lambda e: [], late) and "daily_sent.json" not in files
