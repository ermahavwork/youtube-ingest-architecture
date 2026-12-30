"""Приём ссылки и получение форматов: всё на настоящих роликах."""

import pytest
import yt_dlp

import probe

BUNNY = "aqz-KE-bpKQ"  # Big Buck Bunny, 10 минут, до 2160p


@pytest.mark.parametrize("url", [
    f"https://www.youtube.com/watch?v={BUNNY}",
    f"https://youtu.be/{BUNNY}?si=abc",
    f"https://www.youtube.com/shorts/{BUNNY}",
    f"https://www.youtube.com/embed/{BUNNY}",
    f"https://m.youtube.com/watch?list=PLxyz&v={BUNNY}&index=3",
])
def test_any_link_form_gives_one_key(url, good):
    assert probe.video_id(url) == BUNNY
    assert probe.resolve(url, good)["id"] == BUNNY


def test_not_a_video_link_has_no_key():
    assert probe.video_id("https://www.youtube.com/@LofiGirl/live") is None


VERTICAL = "dQ9NDe3BaEk"  # вертикальный ролик: 480x854, 608x1080, 720x1280, 1080x1920


@pytest.mark.parametrize("video", [BUNNY, "dQw4w9WgXcQ", "9bZkp7q19f0", "LXb3EKWsInQ"])
def test_default_profile_takes_exactly_720(video, good):
    info = probe.resolve(f"https://www.youtube.com/watch?v={video}", good)
    assert info["height"] == 720


@pytest.mark.parametrize("resolution, expected", [(720, 720), (1080, 1080), (1440, 1440), (None, 2160)])
def test_resolution_setting(resolution, expected, good):
    info = probe.resolve(f"https://www.youtube.com/watch?v={BUNNY}", good, resolution=resolution)
    assert info["height"] == expected


def test_ceiling_above_what_video_has_gives_its_best(good):
    info = probe.resolve("https://www.youtube.com/watch?v=9bZkp7q19f0", good, resolution=2160)
    assert info["height"] == 1080


def test_720p_is_the_shorter_side_of_the_frame(good):
    info = probe.resolve(f"https://www.youtube.com/shorts/{VERTICAL}", good)
    sides = {(f["width"], f["height"]) for f in info["formats"] if f.get("width") and f.get("height")}
    assert (480, 854) in sides
    assert (info["width"], info["height"]) == (720, 1280)


@pytest.mark.parametrize("codec, video", [("av01", "av01"), ("vp9", "vp"), ("h264", "avc1")])
def test_codec_setting(codec, video, good, measured):
    info = probe.resolve(f"https://www.youtube.com/watch?v={BUNNY}", good, codec=codec)
    megabytes = round(info["requested_formats"][0]["filesize"] / 1e6, 1)
    measured.setdefault("720p_video_megabytes_10min", {})[codec] = megabytes
    assert info["vcodec"].startswith(video) and info["height"] == 720


def test_h264_profile_is_a_plain_mp4(good):
    info = probe.resolve(f"https://www.youtube.com/watch?v={BUNNY}", good, codec="h264")
    assert info["acodec"].startswith("mp4a") and info["ext"] == "mp4"


def test_missing_codec_falls_back_instead_of_refusing(good):
    info = probe.resolve("https://www.youtube.com/watch?v=HrQuxQrpz38", good, codec="av01")
    assert not info["vcodec"].startswith("av01") and info["height"] == 720


@pytest.mark.parametrize("video, expected", [
    ("jNQXAC9IVRw", "below_720p"),  # первый ролик YouTube, максимум 240p
    ("6kLq3WMV1nU", "needs_account"),  # возрастное ограничение
    ("aaaaaaaaaaa", "gone"),
    ("XOacA3RYrXk", "not_a_vod"),
])
def test_refusal_classes(video, expected, good):
    with pytest.raises(yt_dlp.utils.DownloadError) as error:
        probe.resolve(f"https://www.youtube.com/watch?v={video}", good)
    assert probe.classify(str(error.value)) == expected


def test_live_stream_is_seen_before_download(good):
    info = probe.resolve("https://www.youtube.com/@LofiGirl/live", good)
    assert info["live_status"] == "is_live"


def test_flagged_egress_is_refused_before_formats(flagged):
    """Отказ не строго постоянный: изредка такой выход проходит, поэтому три попытки."""
    refusals = []
    for _ in range(3):
        try:
            probe.resolve(f"https://www.youtube.com/watch?v={BUNNY}", flagged)
        except yt_dlp.utils.DownloadError as error:
            refusals.append(probe.classify(str(error)))
    assert "egress_flagged" in refusals


@pytest.mark.parametrize("url", [
    "https://vkvideo.ru/video-22822305_456241864",
    "https://archive.org/details/BigBuckBunny_124",
])
def test_same_rules_work_for_other_services(url, good):
    info = probe.resolve(url, good)
    assert info["id"] and info["height"] >= 720
