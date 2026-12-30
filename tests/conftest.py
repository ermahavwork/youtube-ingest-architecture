import json
import os
import subprocess
import time
from pathlib import Path

import pytest

RESULTS = Path(__file__).parent.parent / "results" / "measurements.json"


def _egress(name: str) -> str | None:
    value = os.environ.get(name)
    return "" if value == "direct" else value


@pytest.fixture(scope="session")
def good() -> str:
    """Выход, с которого YouTube отдаёт форматы. По умолчанию — напрямую."""
    return _egress("YT_PROXY") or ""


@pytest.fixture(scope="session")
def flagged() -> str:
    proxy = _egress("YT_FLAGGED_PROXY")
    if proxy is None:
        pytest.skip("YT_FLAGGED_PROXY не задан: нет выхода, который YouTube считает ботом")
    return proxy


@pytest.fixture(scope="session")
def measured():
    data = {}
    yield data
    RESULTS.parent.mkdir(exist_ok=True)
    RESULTS.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


@pytest.fixture(autouse=True)
def pause():
    """Держим темп далеко от предела YouTube на запросы плеера."""
    yield
    time.sleep(3)


def ffprobe(path: Path) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        check=True, capture_output=True, text=True,
    ).stdout
    return json.loads(out)
