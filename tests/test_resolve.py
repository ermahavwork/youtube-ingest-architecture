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


@pytest.mark.parametrize("video", [BUNNY, "dQw4w9WgXcQ", "9bZkp7q19f0", "LXb3EKWsInQ"])
def test_picks_lowest_resolution_not_below_720(video, good):
    info = probe.resolve(f"https://www.youtube.com/watch?v={video}", good)
    heights = {f["height"] for f in info["formats"] if (f.get("height") or 0) >= 720}
    assert info["height"] == min(heights) == 720


def test_codec_changes_size_of_the_same_720p(good, measured):
    info = probe.resolve(f"https://www.youtube.com/watch?v={BUNNY}", good)
    sizes = {
        f["vcodec"].split(".")[0]: round(f["filesize"] / 1e6, 1)
        for f in info["formats"]
        if f.get("height") == 720 and f.get("filesize")
    }
    measured["720p_megabytes_by_codec_10min"] = sizes
    assert sizes["av01"] < sizes["vp9"] < sizes["avc1"]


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
    with pytest.raises(yt_dlp.utils.DownloadError) as error:
        probe.resolve(f"https://www.youtube.com/watch?v={BUNNY}", flagged)
    assert probe.classify(str(error.value)) == "egress_flagged"


@pytest.mark.parametrize("url", [
    "https://vkvideo.ru/video-22822305_456241864",
    "https://archive.org/details/BigBuckBunny_124",
])
def test_same_rules_work_for_other_services(url, good):
    info = probe.resolve(url, good)
    assert info["id"] and info["height"] >= 720
