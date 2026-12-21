"""
`import ormai.store` must work when an optional ORM is installed but not set up.
"""

import os
import subprocess
import sys

import pytest


def test_import_store_with_unconfigured_django() -> None:
    pytest.importorskip("django")
    env = {k: v for k, v in os.environ.items() if k != "DJANGO_SETTINGS_MODULE"}
    code = (
        "import ormai.store, ormai.quickstart.sqlalchemy; "
        "assert 'DjangoAuditStore' not in ormai.store.__all__; "
        "assert 'JsonlAuditStore' in ormai.store.__all__"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], env=env, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
