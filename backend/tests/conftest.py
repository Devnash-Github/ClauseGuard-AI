"""Tests use a separate clauseguard_test database and never call the real LLM."""
import os

from sqlalchemy import create_engine, make_url, text

from app.core.config import get_settings

_main_url = make_url(get_settings().database_url)
TEST_URL = _main_url.set(database="clauseguard_test")
os.environ["DATABASE_URL"] = TEST_URL.render_as_string(hide_password=False)
os.environ["GROQ_API_KEY"] = "test-key-not-real"
get_settings.cache_clear()

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.agents import compliance, extraction, redline, validation  # noqa: E402
from app.database.models import Base  # noqa: E402
from app.database.session import engine  # noqa: E402
from app.main import app  # noqa: E402

GOOD_REDLINES = {
    "R2": "Either party may terminate this Agreement for convenience upon thirty (30) days' prior written notice to the other party.",
    "R3": "This Agreement shall renew for successive twelve (12) month terms unless either party gives notice of non-renewal at least thirty (30) days before the end of the then-current term, without penalty.",
    "R4": "All customer data shall remain the property of Zycus or the applicable customer.",
    "R5": "Each party shall indemnify the other party against third-party claims.",
    "R6": "Customer shall pay each invoice within thirty (30) days of receipt (Net 30).",
}


class FakeLLM:
    """Stands in for app.services.llm.invoke_structured. Change the attributes to vary behaviour."""

    def __init__(self):
        self.calls = []
        self.fail = {}  # schema name -> exception
        self.assessments = []
        self.observations = []
        self.redlines = dict(GOOD_REDLINES)
        self.reject = lambda item: False

    def __call__(self, schema, system, payload, *, validator=False):
        name = schema.__name__
        self.calls.append(name)
        if name in self.fail:
            raise self.fail[name]
        if name == "ComplianceOutput":
            return schema(assessments=self.assessments, observations=self.observations)
        if name == "DraftOutput":
            return schema(drafts=[
                {"id": i["id"], "proposed_text": self.redlines[i["id"].split("-")[1]],
                 "explanation": "test", "assumptions": [], "legal_notes": []} for i in payload])
        if name == "ReviewOutput":
            reviews = []
            for item in payload:
                ok = not self.reject(item)
                reviews.append({"id": item["id"], "satisfies_rule": ok, "addresses_violation": ok,
                                "no_unsupported_obligations": True, "preserves_other_terms": True,
                                "grounded": True, "certain": True, "feedback": "ok" if ok else "Fix it."})
            return schema(reviews=reviews)
        if name == "ClauseStarts":
            return schema(clauses=[{"block_index": 0, "heading": "Terms"}])
        raise AssertionError(f"Unexpected schema {name}")


@pytest.fixture
def fake_llm(monkeypatch):
    fake = FakeLLM()
    for module in (extraction, compliance, redline, validation):
        monkeypatch.setattr(module, "invoke_structured", fake)
    return fake


@pytest.fixture(scope="session")
def test_database():
    admin = create_engine(_main_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text("DROP DATABASE IF EXISTS clauseguard_test WITH (FORCE)"))
        connection.execute(text("CREATE DATABASE clauseguard_test"))
    admin.dispose()
    yield
    engine.dispose()


@pytest.fixture(scope="session")
def _live_client(test_database):
    with TestClient(app) as test_client:  # startup creates the tables and loads the playbook
        yield test_client


@pytest.fixture
def client(_live_client):
    with engine.begin() as connection:
        for table in reversed(Base.metadata.sorted_tables):
            if not table.name.startswith("playbook"):
                connection.execute(table.delete())
    yield _live_client
    app.dependency_overrides.clear()
