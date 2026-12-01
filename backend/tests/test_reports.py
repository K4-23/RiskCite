# 台账 diff
from app.store.reports import compute_diff


def _f(domain, title, severity, redlines=None):
    return {"domain": domain, "title": title, "severity": severity, "redlines": redlines or []}


def test_added_and_resolved():
    diff = compute_diff([_f("tech", "新发现", "high")], [_f("tech", "旧发现", "low")])
    assert diff["added"] == [{"domain": "tech", "title": "新发现", "severity": "high"}]
    assert diff["resolved"] == [{"domain": "tech", "title": "旧发现", "severity": "low"}]


def test_changed_severity():
    diff = compute_diff([_f("tech", "同一发现", "high")], [_f("tech", "同一发现", "low")])
    assert diff["changed"] and diff["changed"][0]["severity"] == "low → high"


def test_no_change():
    diff = compute_diff([_f("tech", "A", "low")], [_f("tech", "A", "low")])
    assert not (diff["added"] or diff["resolved"] or diff["changed"])


def test_new_ledger_only_resolves_items_with_matching_verified_evidence():
    unreviewed = {**_f("tech", "甲", "medium"), "id": "F-A"}
    remediated = {**_f("tech", "乙", "medium"), "id": "F-B"}
    proof = [{"id": "evidence-1", "text": "完成独立验收", "source": "验收报告", "locator": "第 1 页"}]
    diff = compute_diff([], [unreviewed, remediated], [{"finding_id": "F-B", "evidence": proof}])
    assert diff["unreviewed"] == [{"domain": "tech", "title": "甲", "severity": "medium"}]
    assert diff["resolved"] == [{"domain": "tech", "title": "乙", "severity": "medium", "evidence": proof}]
