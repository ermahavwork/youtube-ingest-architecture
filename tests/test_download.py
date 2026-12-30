"""Скачивание: срок ссылок, привязка к адресу, замедление, докачка, проверка."""

import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qs, urlparse

import pytest
import yt_dlp
from yt_dlp.networking import Request
from yt_dlp.networking.exceptions import HTTPError

import probe
from conftest import ffprobe

BUNNY = "https://www.youtube.com/watch?v=aqz-KE-bpKQ"
SHORT = "https://www.youtube.com/watch?v=HrQuxQrpz38"  # 30 секунд, 720p60
CHUNK = "0-10485759"


@pytest.fixture(scope="module")
def stream_url(good) -> str:
    return probe.resolve(BUNNY, good)["requested_formats"][0]["url"]


def fetch(proxy: str, url: str, byte_range: str | None, seconds: float = 15) -> tuple[int, float]:
    """Читает поток не дольше seconds. Возвращает код ответа и скорость, байт/с."""
    headers = {"Range": f"bytes={byte_range}"} if byte_range else {}
    start, got = time.monotonic(), 0
    with yt_dlp.YoutubeDL(probe.options(proxy)) as ydl, ydl.urlopen(Request(url, headers=headers)) as response:
        while time.monotonic() - start < seconds and (block := response.read(65536)):
            got += len(block)
        return response.status, got / (time.monotonic() - start)


def test_stream_url_lives_about_six_hours(stream_url, measured):
    hours = (int(parse_qs(urlparse(stream_url).query)["expire"][0]) - time.time()) / 3600
    measured["stream_url_ttl_hours"] = round(hours, 1)
    assert 5 < hours < 7


def test_stream_url_works_only_from_the_egress_that_resolved_it(stream_url, good, flagged):
    assert fetch(good, stream_url, "0-1023")[0] == 206
    with pytest.raises(HTTPError) as error:
        fetch(flagged, stream_url, "0-1023")
    assert probe.classify(str(error.value)) == "url_rejected"


def test_open_ended_request_is_throttled_and_ranges_are_not(stream_url, good, measured):
    _, whole = fetch(good, stream_url, None)
    _, ranged = fetch(good, stream_url, CHUNK)
    measured["open_ended_request_kb_per_s"] = round(whole / 1024)
    measured["ten_megabyte_range_kb_per_s"] = round(ranged / 1024)
    assert ranged > 2 * whole


def test_parallel_ranges_are_not_slower_than_one(stream_url, good, measured):
    size = 8 * 1024 * 1024
    ranges = [f"{i * size}-{(i + 1) * size - 1}" for i in range(4)]
    _, one = fetch(good, stream_url, ranges[0])
    with ThreadPoolExecutor(4) as pool:
        four = sum(speed for _, speed in pool.map(lambda r: fetch(good, stream_url, r), ranges))
    measured["one_range_kb_per_s"] = round(one / 1024)
    measured["four_parallel_ranges_kb_per_s"] = round(four / 1024)
    assert four > one


def test_downloaded_file_is_checked_against_metadata(good, tmp_path, measured):
    with yt_dlp.YoutubeDL(probe.options(good, paths={"home": str(tmp_path)})) as ydl:
        info = ydl.extract_info(SHORT, download=True)
        path = tmp_path / ydl.prepare_filename(info)
    probed = ffprobe(path.with_suffix("." + info["ext"]))
    video = next(s for s in probed["streams"] if s["codec_type"] == "video")
    measured["short_video"] = {"height": video["height"], "codec": video["codec_name"],
                               "megabytes": round(int(probed["format"]["size"]) / 1e6, 1)}
    assert video["height"] >= 720
    assert any(s["codec_type"] == "audio" for s in probed["streams"])
    assert abs(float(probed["format"]["duration"]) - info["duration"]) < 1


def test_sidecars_are_saved_next_to_the_video(good, tmp_path):
    opts = probe.options(good, sidecars=True, skip_download=True, paths={"home": str(tmp_path)}, outtmpl="%(id)s.%(ext)s")
    with yt_dlp.YoutubeDL(opts) as ydl:
        ydl.extract_info("https://www.youtube.com/shorts/CBpxsRd5u3Y", download=True)
    saved = {p.name.split(".", 1)[1] for p in tmp_path.iterdir()}
    assert "info.json" in saved
    assert saved & {"webp", "jpg"}
    assert any(name.endswith("vtt") for name in saved)


def test_interrupted_download_continues_from_the_part_file(good, tmp_path, measured):
    opts = {"format": "bv*[height>=720]", "outtmpl": "video.%(ext)s", "paths": {"home": str(tmp_path)}}
    killed = subprocess.Popen(
        [sys.executable, "-m", "yt_dlp", "--proxy", good, "-q", "--limit-rate", "300K",
         "-f", opts["format"], "-S", "+res", "-P", str(tmp_path), "-o", opts["outtmpl"], SHORT],
    )
    deadline = time.monotonic() + 90
    while not (kept := sum(p.stat().st_size for p in tmp_path.glob("*.part"))) and time.monotonic() < deadline:
        time.sleep(1)
    killed.kill()
    killed.wait()
    assert kept > 0

    resumed_from = []
    hook = lambda d: resumed_from.append(d["downloaded_bytes"]) if d["status"] == "downloading" else None
    with yt_dlp.YoutubeDL(probe.options(good, **opts, progress_hooks=[hook])) as ydl:
        info = ydl.extract_info(SHORT, download=True)

    measured["resume"] = {"kept_bytes": kept, "continued_from": resumed_from[0], "total": info["filesize"]}
    assert resumed_from[0] >= kept
    assert not list(tmp_path.glob("*.part"))
    video = ffprobe(tmp_path / f"video.{info['ext']}")["streams"][0]
    assert video["height"] >= 720
