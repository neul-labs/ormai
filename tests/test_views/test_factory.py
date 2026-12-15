"""Tests for ViewFactory."""

import pytest

from ormai.core.types import FieldMetadata, ModelMetadata, SchemaMetadata
from ormai.policy.models import FieldAction, FieldPolicy, ModelPolicy, Policy
from ormai.policy.redaction import Redactor
from ormai.views.factory import ViewFactory


def _make_schema() -> SchemaMetadata:
    return SchemaMetadata(
        models={
            "Account": ModelMetadata(
                name="Account",
                table_name="accounts",
                primary_key="id",
                fields={
                    "id": FieldMetadata(name="id", field_type="integer", nullable=False),
                    "account_number": FieldMetadata(name="account_number", field_type="integer", nullable=False),
                    "pin": FieldMetadata(name="pin", field_type="integer", nullable=True),
                    "secret_note": FieldMetadata(name="secret_note", field_type="string", nullable=True),
                    "balance": FieldMetadata(name="balance", field_type="float", nullable=True),
                },
            )
        }
    )


def _make_policy() -> Policy:
    return Policy(
        models={
            "Account": ModelPolicy(
                allowed=True,
                fields={
                    "account_number": FieldPolicy(action=FieldAction.HASH),
                    "pin": FieldPolicy(action=FieldAction.MASK, mask_pattern="****{last4}"),
                    "secret_note": FieldPolicy(action=FieldAction.DENY),
                },
            )
        }
    )


class TestViewFactory:
    def test_denied_fields_are_absent(self):
        factory = ViewFactory(_make_schema(), _make_policy())
        view_cls = factory.get_view("Account")
        assert "secret_note" not in view_cls.model_fields

    def test_allowed_fields_keep_their_type(self):
        factory = ViewFactory(_make_schema(), _make_policy())
        view_cls = factory.get_view("Account")
        row = view_cls(id=1, account_number="hash", pin="****", balance=12.5)
        assert row.id == 1
        assert isinstance(row.id, int)
        assert row.balance == 12.5

    def test_masked_and_hashed_int_fields_accept_redacted_strings(self):
        policy = _make_policy()
        factory = ViewFactory(_make_schema(), policy)
        view_cls = factory.get_view("Account")

        redactor = Redactor(policy.models["Account"])
        redacted = redactor.redact_record({"id": 7, "account_number": 987654321, "pin": 123456, "balance": None})

        validated = view_cls.model_validate(redacted)
        assert isinstance(validated.account_number, str)
        assert isinstance(validated.pin, str)
        assert validated.pin.endswith("3456")

    def test_nullable_fields_default_to_none(self):
        factory = ViewFactory(_make_schema(), _make_policy())
        view_cls = factory.get_view("Account")
        row = view_cls(id=1, account_number="hashed")
        assert row.pin is None
        assert row.balance is None

    def test_get_view_caches_model_class(self):
        factory = ViewFactory(_make_schema(), _make_policy())
        first = factory.get_view("Account")
        second = factory.get_view("Account")
        assert first is second

    def test_get_view_unknown_model_raises_value_error(self):
        factory = ViewFactory(_make_schema(), _make_policy())
        with pytest.raises(ValueError, match="Model not found"):
            factory.get_view("MissingModel")
