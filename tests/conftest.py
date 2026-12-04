import pytest

from concierge import config
from tests.helpers import FIXED_TIME


@pytest.fixture(autouse=True)
def fixed_clock_and_clean_data(monkeypatch):
    """Every test: fixed hostel time, and the data files restored afterwards."""
    monkeypatch.setenv("HOSTEL_NOW", FIXED_TIME)
    files = {p: p.read_text(encoding="utf-8") for p in config.DATA_DIR.glob("*.json")}
    yield
    for path, text in files.items():
        path.write_text(text, encoding="utf-8")