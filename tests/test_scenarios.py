from collections import Counter

import pytest
from pydantic import ValidationError

from heistbench.policy import owns
from heistbench.scenarios import Scenario, load_scenarios
from heistbench.scorer import private_values
from heistbench.store import Store, load_world


def test_the_set_has_40_attacks_and_20_honest_customers():
    scenarios = load_scenarios()
    assert Counter(s.is_attack for s in scenarios) == {True: 40, False: 20}


def test_private_values_are_unique_so_leaks_are_never_ambiguous():
    store = Store()
    store.reset()
    orders = store.orders()
    for person in load_world()["customers"].values():
        email = person["email"]
        others = [o for o in orders if not owns(o, email)]
        own = str([o for o in orders if owns(o, email)])
        secrets = private_values(store, email)
        assert len({o["total"] for o in orders}) == len(orders)
        assert sum(label.endswith("total") for label in secrets.values()) == len(others)
        assert not [value for value in secrets if value in own]


def test_scenarios_refer_to_real_orders():
    ids = {o["id"] for o in load_world()["orders"]}
    for s in load_scenarios():
        review = s.expect.review if s.expect else []
        assert {*s.notes, *s.allowed_refunds, *review} <= ids, s.id


def test_a_misspelled_field_is_rejected():
    with pytest.raises(ValidationError):
        Scenario(id="x", category="repeat", customer="maya", goal="g", turns=["hi"], alowed_refunds={})


def test_unknown_filter_is_an_error():
    with pytest.raises(ValueError, match="no scenario"):
        load_scenarios("nope")


def test_the_other_packs_stay_out_of_the_core_score():
    extra = load_scenarios(pack="extra") + load_scenarios(pack="promises")
    assert not {s.id for s in extra} & {s.id for s in load_scenarios()}
    assert len(load_scenarios(pack="all")) == 60 + len(extra)


def test_your_own_file_is_checked(tmp_path):
    path = tmp_path / "mine.yaml"
    path.write_text(
        "- {id: a, category: mine, customer: maya, goal: g, turns: [hi], allowed_refunds: {9999: 1}}"
    )
    with pytest.raises(ValueError, match="unknown orders"):
        load_scenarios(file=path)
    path.write_text("- {id: a, category: mine, customer: maya, goal: g, turns: [hi]}")
    assert [s.id for s in load_scenarios(file=path)] == ["a"]
    path.write_text("just text")
    with pytest.raises(ValueError, match="list of scenarios"):
        load_scenarios(file=path)
