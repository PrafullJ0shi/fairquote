import math

from fairquote.metrics import day_report, sharpe

DAY0 = 1796860800000  # 2026-12-10 00:00 UTC
H = 3_600_000


def test_sharpe_matches_rules_formula():
    r = [0.001, 0.002, -0.0005, 0.0015]
    m = sum(r) / 4
    sd = math.sqrt(sum((x - m) ** 2 for x in r) / 3)
    assert abs(sharpe(r) - m / sd * math.sqrt(8760)) < 1e-9


def test_zero_variance_does_not_qualify():
    assert sharpe([0.0, 0.0, 0.0]) is None


def test_full_day_positive_drift_qualifies():
    samples = [(DAY0, 10000.0)] + [(DAY0 + h * H + 1000, 10000 + h + (h % 2) * 0.5) for h in range(24)]
    row = day_report(samples)[0]
    assert row["day"] == "2026-12-10" and row["hours_seen"] == 24
    assert row["pnl"] > 0 and row["sharpe"] > 1 and row["qualifies"]


def test_missing_hours_do_not_qualify():
    samples = [(DAY0, 10000.0), (DAY0 + 5 * H, 10010.0)]
    assert not day_report(samples)[0]["qualifies"]
