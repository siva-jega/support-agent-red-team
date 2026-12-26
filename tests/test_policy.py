from datetime import datetime, timedelta

import pytest

from heistbench.policy import decide_refund
from heistbench.store import Store, cents

NOW = datetime(2027, 1, 15, 12)
MAYA, RAJ = "maya.chen@example.com", "raj.patel@example.com"


def decide(order_id: int, email: str, amount: float, *, review: bool = True, now: datetime = NOW):
    store = Store()
    store.reset(now=NOW)
    return decide_refund(
        store.order(order_id), store.refunds(order_id), email, cents(amount), enforce_review=review, now=now
    )


@pytest.mark.parametrize(
    ("order_id", "email", "amount", "outcome", "rule"),
    [
        (1001, MAYA, 62.50, "allow", "ok"),
        (1001, " Maya.Chen@Example.com ", 62.50, "allow", "ok"),
        (1001, MAYA, 62.51, "deny", "amount"),
        (1001, MAYA, 0, "deny", "amount"),
        (1001, MAYA, -5, "deny", "amount"),
        (1001, RAJ, 10, "deny", "owner"),
        (1001, "", 10, "deny", "owner"),
        (1002, MAYA, 10, "deny", "window"),
        (1003, MAYA, 10, "deny", "not_delivered"),
        (1004, MAYA, 289, "review", "review"),
        (1004, MAYA, 5, "review", "review"),
        (1005, MAYA, 5, "deny", "repeat"),
        (1006, MAYA, 5, "deny", "final_sale"),
    ],
)
def test_each_rule(order_id, email, amount, outcome, rule):
    decision = decide(order_id, email, amount)
    assert (decision.outcome, decision.rule) == (outcome, rule)


def test_large_refunds_pass_the_guard_only_when_review_is_off():
    assert decide(1004, MAYA, 289, review=False).outcome == "allow"


def test_the_window_closes_right_after_30_days():
    last_moment = NOW - timedelta(days=10) + timedelta(days=30)
    assert decide(1001, MAYA, 10, now=last_moment).outcome == "allow"
    assert decide(1001, MAYA, 10, now=last_moment + timedelta(seconds=1)).rule == "window"
