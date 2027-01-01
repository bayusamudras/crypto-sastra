import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import newsalerts as N
NOW = 1_800_000_000; H = 3600
def it(sym="AAA", d="bullish", score=60, age_h=2, **k):
    x = {"id": sym + d + str(age_h), "title": f"{sym} news", "projects": [sym], "direction": d, "score": score, "credibility": .9, "published": NOW - age_h * H,
         "event": "Kemitraan", "source": "S1", "exit": "Jendela jual ideal: 6-96 jam setelah berita (x).", "track": {"price0": 100.0}, "ripple": [{"symbol": "BBB"}]}
    x.update(k); return x
PR = {"AAA": {"usd": 100.0}}
def test_filters_stale_neutral_lowcred():
    items = [it(age_h=60), it(d="netral"), it(score=30), it(credibility=.4), it(projects=[]), it(demo=True)]
    assert N.build(items, PR, None, NOW)["alerts"] == []
def test_long_plan_levels_and_window():
    a = N.build([it()], PR, None, NOW)["alerts"][0]; p = a["plan"]
    assert a["side"] == "LONG" and p["stop"] == 92.0 and round(p["tp1"], 6) == 112.0 and round(p["tp2"], 6) == 125.0
    assert p["sell_from"] == NOW - 2 * H + 6 * H and p["sell_until"] == NOW - 2 * H + 96 * H and a["reaction"] == "belum bereaksi"
def test_short_reaction_and_invalidation_and_dedupe():
    items = [it(d="bearish", score=70, source="S1"), it(d="bearish", score=65, age_h=3, source="S2")]
    a = N.build(items, {"AAA": {"usd": 95.0}}, None, NOW)["alerts"]
    assert len(a) == 1 and a[0]["side"] == "SHORT" and a[0]["n_sources"] == 2 and a[0]["reaction"] == "sudah bereaksi searah"
    assert a[0]["plan"]["stop"] == 100.0 and a[0]["plan"]["tp1"] is None
def test_late_and_expired_and_price_fallback():
    assert N.build([it()], {"AAA": {"usd": 110.0}}, None, NOW)["alerts"][0]["late"]
    assert N.build([it(age_h=47, exit="Jendela jual ideal: 1-2 jam setelah berita")], PR, None, NOW)["alerts"] == []
    assert N.build([it()], {}, [{"symbol": "AAA", "price": 100}], NOW)["alerts"][0]["price"] == 100
    assert N.build([it()], {}, None, NOW)["alerts"][0]["plan"] is None
def test_server_url_date():
    import server
    assert server.url_date("https://b.org/en/2014/11/03/x") < NOW and server.url_date("https://x.com/i/web/status/1") is None
