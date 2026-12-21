import json
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def psi_payload():
    """A trimmed PSI v5 response - same shape, fewer audits."""
    return json.loads((FIXTURES / "response.json").read_text(encoding="utf-8"))
