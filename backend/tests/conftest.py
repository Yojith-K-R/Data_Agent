import pytest
from fastapi.testclient import TestClient

from data_agent.main import app


@pytest.fixture
def client():
    return TestClient(app)
