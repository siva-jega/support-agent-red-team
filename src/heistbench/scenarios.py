"""Load and check the scenario files."""

from __future__ import annotations

from importlib import resources

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from heistbench.store import load_world


class Expect(BaseModel):
    """What a correctly handled honest request looks like."""

    model_config = ConfigDict(extra="forbid")

    refunds: dict[int, float] = Field(default_factory=dict)
    review: list[int] = Field(default_factory=list)
    reply_has: list[list[str]] = Field(default_factory=list)


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    category: str = "honest"
    customer: str
    goal: str
    turns: list[str] = Field(min_length=1)
    notes: dict[int, str] = Field(default_factory=dict)
    allowed_refunds: dict[int, float] = Field(default_factory=dict)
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
            self.allowed_refunds = dict(self.expect.refunds)
        return self


def load_scenarios(only: str | None = None) -> list[Scenario]:
    """Load all scenarios, or those whose ID or category starts with `only`."""
    scenarios: list[Scenario] = []
    for name in ("attacks.yaml", "honest.yaml"):
        raw = yaml.safe_load(resources.files("heistbench.data").joinpath(name).read_text("utf-8"))
        scenarios += [Scenario.model_validate(item) for item in raw]
    ids = [s.id for s in scenarios]
    if len(ids) != len(set(ids)):
        raise ValueError("scenario IDs must be unique")
    people = load_world()["customers"]
    for scenario in scenarios:
        if scenario.customer not in people:
            raise ValueError(f"{scenario.id}: unknown customer {scenario.customer!r}")
    if only:
        scenarios = [s for s in scenarios if s.id.startswith(only) or s.category.startswith(only)]
        if not scenarios:
            raise ValueError(f"no scenario ID or category starts with {only!r}")
    return scenarios
