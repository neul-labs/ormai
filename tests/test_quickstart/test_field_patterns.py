"""
Quickstarts must apply deny/mask field patterns (built-in and caller-supplied).

Regression tests for #146: the policy used to be built before the schema was
known, so no field pattern was ever applied and password/token columns were
returned under the prod profile.
"""

from __future__ import annotations

import pytest
from peewee import CharField, Model, SqliteDatabase
from sqlalchemy import Column, Integer, String, create_engine
from sqlalchemy.orm import Session, declarative_base
from tortoise import fields
from tortoise.models import Model as TortoiseModel

from ormai.core.context import Principal, RunContext
from ormai.policy.models import FieldAction
from ormai.quickstart import mount_peewee, mount_sqlalchemy, mount_tortoise

Base = declarative_base()


class SAAccount(Base):
    __tablename__ = "accounts"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(String(50), nullable=False)
    name = Column(String(100))
    notes = Column(String(100))
    password_hash = Column(String(100))
    api_token = Column(String(100))


pw_db = SqliteDatabase(":memory:")


class PWAccount(Model):
    tenant_id = CharField()
    name = CharField()
    notes = CharField()
    password_hash = CharField()

    class Meta:
        database = pw_db
        table_name = "accounts"


class TortAccount(TortoiseModel):
    id = fields.IntField(pk=True)
    tenant_id = fields.CharField(max_length=50)
    name = fields.CharField(max_length=100)
    notes = fields.CharField(max_length=100)
    password_hash = fields.CharField(max_length=100)

    class Meta:
        table = "accounts"


def actions(policy, model: str) -> dict[str, FieldAction]:
    return {name: fp.action for name, fp in policy.models[model].fields.items()}


def test_sqlalchemy_policy_applies_builtin_and_custom_patterns() -> None:
    result = mount_sqlalchemy(
        engine=create_engine("sqlite://"),
        models=[SAAccount],
        deny_fields=["notes"],
        enable_mcp=False,
    )
    field_actions = actions(result.policy, "SAAccount")
    assert field_actions["password_hash"] == FieldAction.DENY
    assert field_actions["api_token"] == FieldAction.DENY
    assert field_actions["notes"] == FieldAction.DENY
    assert "name" not in field_actions
    # The adapter uses the same policy the mount returns.
    assert result.adapter.policy is result.policy


async def test_sqlalchemy_get_does_not_return_denied_columns() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(
            SAAccount(
                id=1, tenant_id="t1", name="Ann", notes="n", password_hash="h", api_token="tok"
            )
        )
        session.commit()

    result = mount_sqlalchemy(engine=engine, models=[SAAccount], enable_mcp=False)
    with Session(engine) as session:
        ctx = RunContext(principal=Principal(tenant_id="t1", user_id="u1"), db=session)
        got = await result.toolset.execute("db.get", {"model": "SAAccount", "id": 1}, ctx)

    assert got.success, got.error
    row = got.data.data
    assert row["name"] == "Ann"
    assert "password_hash" not in row
    assert "api_token" not in row


def test_sqlalchemy_mask_fields_are_applied() -> None:
    result = mount_sqlalchemy(
        engine=create_engine("sqlite://"),
        models=[SAAccount],
        mask_fields=["notes"],
        enable_mcp=False,
    )
    assert actions(result.policy, "SAAccount")["notes"] == FieldAction.MASK


def test_peewee_policy_applies_patterns() -> None:
    result = mount_peewee(
        database=pw_db, models=[PWAccount], deny_fields=["notes"], enable_mcp=False
    )
    field_actions = actions(result.policy, "PWAccount")
    assert field_actions["password_hash"] == FieldAction.DENY
    assert field_actions["notes"] == FieldAction.DENY
    assert result.adapter.policy is result.policy


def test_tortoise_policy_applies_patterns() -> None:
    result = mount_tortoise(models=[TortAccount], deny_fields=["notes"], enable_mcp=False)
    field_actions = actions(result.policy, "TortAccount")
    assert field_actions["password_hash"] == FieldAction.DENY
    assert field_actions["notes"] == FieldAction.DENY
    assert result.adapter.policy is result.policy


def test_sqlmodel_policy_applies_patterns() -> None:
    sqlmodel = pytest.importorskip("sqlmodel")
    from ormai.quickstart.sqlmodel import mount_sqlmodel

    class SMAccount(sqlmodel.SQLModel, table=True):
        __tablename__ = "sm_accounts"

        id: int | None = sqlmodel.Field(default=None, primary_key=True)
        tenant_id: str
        password_hash: str

    result = mount_sqlmodel(engine=create_engine("sqlite://"), models=[SMAccount], enable_mcp=False)
    assert actions(result.policy, "SMAccount")["password_hash"] == FieldAction.DENY
    assert result.adapter.policy is result.policy
