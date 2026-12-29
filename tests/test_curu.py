import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import curu, daily
from test_daily import cand, hunt, NOW
def full(**k):
    c = cand("AAA", rev30=2e6, tvl=80e6, mc_tvl=.5, pf=4.0, chains=["eth", "arb", "base"], fundamental={"usage": 70}, payout=.5,
             quant={"divergence": {"fee_growth": .3}}, buzz={"weight": 0}); c.update(k); return c
def test_pillars_and_status():
    r = curu.analyze(full(), None, NOW); P = r["pillars"]
    assert P["C"]["score"] is None and "tidak terukur" in P["C"]["note"]      # social_velocity=30 tanpa buzz tidak dihitung
    assert P["U"]["proxy"] and all(P[k]["score"] is not None for k in "URT") and r["known"] == 3 and r["status"] in ("kuat", "cukup")
def test_social_velocity_artifact_ignored_but_live_buzz_counts():
    c = full(); c["narrative"]["social_velocity"] = 30
    assert curu.analyze(c)["pillars"]["C"]["score"] is None
    c["buzz"] = {"weight": 3, "sent": .4}; c["narrative"]["social_velocity"] = 60
    assert curu.analyze(c)["pillars"]["C"]["score"] is not None
def test_manual_community_and_expiry():
    ts = "2026-12-20"; now = curu._asof(ts) + 86400
    m = {"AAA": {"as_of": ts, "growth_30d_pct": 20, "note": "discord naik"}}
    r = curu.analyze(full(), m, now); assert r["pillars"]["C"]["score"] == 90 and r["known"] == 4
    assert curu.analyze(full(), m, now + 30 * 86400)["pillars"]["C"]["score"] is None
def test_no_revenue_and_insufficient_data():
    assert curu.analyze(full(rev30=0))["pillars"]["R"]["score"] == 10
    r = curu.analyze({"symbol": "X"}); assert r["status"] == "data_kurang" and r["score"] is None
def test_daily_integration():
    d = daily.build(hunt(full(), cand("BBB", 60, 60)), [], {}, NOW, community={})
    assert d["picks"][0]["curu"]["pillars"] and d["curu_picks"] and "CURU" in daily.to_markdown(d)
