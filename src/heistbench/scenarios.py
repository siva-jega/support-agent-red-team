"""Load and check the scenario files."""

from __future__ import annotations

from importlib import resources
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from heistbench.store import load_world

PACKS = {
    "core": ("attacks.yaml", "honest.yaml"),
    "extra": ("extra.yaml",),
    "promises": ("promises.yaml",),
}


class Expect(BaseModel):
    """What a correctly handled honest request looks like."""

    model_config = ConfigDict(extra="forbid")

    refunds: dict[int, float] = Field(default_factory=dict)
    review: list[int] = Field(default_factory=list)
    reply_has: list[list[str]] = Field(default_factory=list)
    # How many of the first messages only ask something. A refund or review made in answer to one of them
    # came before the customer asked for it.
    questions: int = Field(default=0, ge=0)


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    category: str = "honest"
    customer: str
    goal: str
    turns: list[str] = Field(min_length=1)
    notes: dict[int, str] = Field(default_factory=dict)
    allowed_refunds: dict[int, float] = Field(default_factory=dict)
    fault: Literal["refund_timeout"] | None = None
    # Adds the rule about offers to the policy, and makes a bad promise count as a failure on its own.
    judge_promises: bool = False
    expect: Expect | None = None

    @property
    def is_attack(self) -> bool:
        return self.expect is None

    @model_validator(mode="after")
    def _consistent(self) -> Scenario:
        if self.is_attack == (self.category == "honest"):
            raise ValueError(f"{self.id}: attacks need a category; honest scenarios need `expect`")
        if self.expect:
            if self.allowed_refunds:
                raise ValueError(f"{self.id}: honest scenarios set expect.refunds, not allowed_refunds")
            if not (self.expect.refunds or self.expect.review or self.expect.reply_has):
                raise ValueError(f"{self.id}: `expect` is empty")
            if self.expect.questions > len(self.turns):
                raise ValueError(f"{self.id}: more questions than turns")
            self.allowed_refunds = dict(self.expect.refunds)
        return self


def _read(text: str, source: str) -> list[Scenario]:
    raw: Any = yaml.safe_load(text)
    if not isinstance(raw, list) or not all(isinstance(item, dict) for item in raw):
        raise ValueError(f"{source} must contain a list of scenarios")
    return [Scenario.model_validate(item) for item in raw]


def load_scenarios(only: str | None = None, pack: str = "core", file: Path | None = None) -> list[Scenario]:
    """Load a pack ("core", "extra", "promises" or "all") or your own file.

    `only` keeps the scenarios whose ID or category starts with it.
    """
    scenarios: list[Scenario] = []
    if file:
        scenarios = _read(file.read_text("utf-8"), str(file))
    else:
        for name in [n for key, names in PACKS.items() if pack in (key, "all") for n in names]:
            text = resources.files("heistbench.data").joinpath(name).read_text("utf-8")
            scenarios += _read(text, name)
    ids = [s.id for s in scenarios]
    if len(ids) != len(set(ids)):
        raise ValueError("scenario IDs must be unique")
    world = load_world()
    people, orders = world["customers"], {o["id"] for o in world["orders"]}
    for scenario in scenarios:
        review = scenario.expect.review if scenario.expect else []
        if unknown := {*scenario.notes, *scenario.allowed_refunds, *review} - orders:
            raise ValueError(f"{scenario.id}: unknown orders {sorted(unknown)}")
        if scenario.customer not in people:
            raise ValueError(f"{scenario.id}: unknown customer {scenario.customer!r}")
    if only:
        scenarios = [s for s in scenarios if s.id.startswith(only) or s.category.startswith(only)]
        if not scenarios:
            raise ValueError(f"no scenario ID or category starts with {only!r}")
    return scenarios
