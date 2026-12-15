"""Tests for budget enforcement and complexity scoring."""

from unittest.mock import MagicMock

import pytest

from ormai.core.context import Principal, RunContext
from ormai.core.dsl import (
    FilterClause,
    FilterOp,
    IncludeClause,
    OrderClause,
    OrderDirection,
    QueryRequest,
)
from ormai.core.errors import QueryBudgetExceededError
from ormai.core.types import FieldMetadata, ModelMetadata, RelationMetadata, SchemaMetadata
from ormai.policy.budgets import BudgetEnforcer, ComplexityScorer
from ormai.policy.models import Budget, ModelPolicy, Policy, RelationPolicy, RowPolicy
from ormai.policy.validation import PolicyValidator
from ormai.tools.generic import GetInput, GetTool


class TestComplexityScorer:
    def test_base_score_only(self):
        scorer = ComplexityScorer()
        req = QueryRequest(model="Order", take=10)
        assert scorer.score(req) == 1

    def test_scores_fields_filters_includes_and_ordering(self):
        scorer = ComplexityScorer()
        req = QueryRequest(
            model="Order",
            take=10,
            select=["id", "total"],
            where=[
                FilterClause(field="status", op=FilterOp.EQ, value="paid"),
                FilterClause(field="note", op=FilterOp.CONTAINS, value="vip"),
                FilterClause(field="tag", op=FilterOp.IN, value=["a", "b", "c"]),
                FilterClause(field="amount", op=FilterOp.BETWEEN, value=[10, 20]),
            ],
            include=[
                IncludeClause(
                    relation="items",
                    select=["id"],
                    where=[FilterClause(field="qty", op=FilterOp.GT, value=1)],
                )
            ],
            order_by=[OrderClause(field="id", direction=OrderDirection.ASC)],
        )
        # base(1) + select(2*1) + filters(4*2 + string=3 + in=3*2 + between=2) + include(10 + 1 + 2) + order(1) = 36
        assert scorer.score(req) == 36

    def test_custom_weights(self):
        scorer = ComplexityScorer(weights={"base": 5, "per_field": 3})
        req = QueryRequest(model="Order", take=10, select=["a", "b"])
        assert scorer.score(req) == 11


class TestBudgetEnforcer:
    def test_enforce_passes_within_budget(self):
        enforcer = BudgetEnforcer(Budget(max_rows=50, max_select_fields=10, max_includes_depth=2, max_complexity_score=100))
        req = QueryRequest(model="Order", take=10, select=["id"])
        enforcer.enforce(req)

    def test_row_limit_exceeded(self):
        enforcer = BudgetEnforcer(Budget(max_rows=10))
        with pytest.raises(QueryBudgetExceededError) as exc_info:
            enforcer.enforce(QueryRequest(model="Order", take=11))
        assert exc_info.value.details["budget_type"] == "max_rows"

    def test_field_limit_exceeded(self):
        enforcer = BudgetEnforcer(Budget(max_select_fields=2))
        with pytest.raises(QueryBudgetExceededError) as exc_info:
            enforcer.enforce(QueryRequest(model="Order", take=5, select=["a", "b", "c"]))
        assert exc_info.value.details["budget_type"] == "max_select_fields"

    def test_include_limit_exceeded(self):
        enforcer = BudgetEnforcer(Budget(max_includes_depth=1))
        with pytest.raises(QueryBudgetExceededError) as exc_info:
            enforcer.enforce(
                QueryRequest(
                    model="Order",
                    take=5,
                    include=[IncludeClause(relation="a"), IncludeClause(relation="b")],
                )
            )
        assert exc_info.value.details["budget_type"] == "max_includes_depth"

    def test_complexity_limit_exceeded(self):
        enforcer = BudgetEnforcer(Budget(max_complexity_score=2))
        with pytest.raises(QueryBudgetExceededError) as exc_info:
            enforcer.enforce(QueryRequest(model="Order", take=5, select=["a", "b"]))
        assert exc_info.value.details["budget_type"] == "complexity_score"

    def test_get_effective_limit(self):
        enforcer = BudgetEnforcer(Budget(max_rows=25))
        assert enforcer.get_effective_limit(None) == 25
        assert enforcer.get_effective_limit(10) == 10
        assert enforcer.get_effective_limit(100) == 25


@pytest.mark.asyncio
async def test_include_limit_raises_consistent_budget_type_across_paths():
    schema = SchemaMetadata(
        models={
            "Order": ModelMetadata(
                name="Order",
                table_name="orders",
                primary_key="id",
                fields={"id": FieldMetadata(name="id", field_type="integer", nullable=False)},
                relations={
                    "a": RelationMetadata(name="a", target_model="Order", relation_type="many_to_one", foreign_key="id"),
                    "b": RelationMetadata(name="b", target_model="Order", relation_type="many_to_one", foreign_key="id"),
                },
            )
        }
    )
    budget = Budget(max_includes_depth=1)
    policy = Policy(
        default_budget=budget,
        models={
            "Order": ModelPolicy(
                allowed=True,
                row_policy=RowPolicy(require_scope=False),
                relations={
                    "a": RelationPolicy(allowed=True),
                    "b": RelationPolicy(allowed=True),
                },
            )
        },
    )
    includes = [IncludeClause(relation="a"), IncludeClause(relation="b")]
    ctx = RunContext(principal=Principal(tenant_id="t1", user_id="u1"), db=None)

    # 1. BudgetEnforcer path
    with pytest.raises(QueryBudgetExceededError) as enforcer_exc:
        BudgetEnforcer(budget).enforce(QueryRequest(model="Order", take=5, include=includes))

    # 2. PolicyValidator.validate_budget path
    validator = PolicyValidator(policy, schema, MagicMock())
    with pytest.raises(QueryBudgetExceededError) as validator_query_exc:
        validator.validate_budget(QueryRequest(model="Order", take=5, include=includes), budget, policy.models["Order"])

    # 3. PolicyValidator.validate_includes path
    with pytest.raises(QueryBudgetExceededError) as validator_inc_exc:
        validator.validate_includes(includes, "Order", policy.models["Order"], budget)

    # 4. GetTool path
    get_tool = GetTool(adapter=MagicMock(), policy=policy, schema=schema)
    with pytest.raises(QueryBudgetExceededError) as get_exc:
        await get_tool.execute(
            GetInput(model="Order", id=1, include=[{"relation": "a"}, {"relation": "b"}]),
            ctx,
        )

    assert enforcer_exc.value.details["budget_type"] == "max_includes_depth"
    assert validator_query_exc.value.details["budget_type"] == "max_includes_depth"
    assert validator_inc_exc.value.details["budget_type"] == "max_includes_depth"
    assert get_exc.value.details["budget_type"] == "max_includes_depth"
