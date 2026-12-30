"""Правила узла скачивания из README. Каждое проверяется живыми тестами в tests/."""

import re

import yt_dlp

# Не ниже 720p. Из подходящих берём наименьшее разрешение, кодек и звук для него — лучшие.
FORMAT = "bv*[height>=720]+ba/b[height>=720]"
FORMAT_SORT = ["+res"]

_ID = re.compile(r"(?:youtu\.be/|[?&]v=|/(?:shorts|embed|live)/)([\w-]{11})(?![\w-])")

# Подстрока ответа YouTube -> класс отказа. Что делать с каждым классом — README, раздел 6.
_CLASSES = (
    ("not a bot", "egress_flagged"),
    ("confirm your age", "needs_account"),
    ("live stream recording is not available", "not_a_vod"),
    ("is unavailable", "gone"),
    ("Requested format is not available", "below_720p"),
    ("HTTP Error 403", "url_rejected"),
)


def video_id(url: str) -> str | None:
    """Ключ дедупликации: один ролик приходит ссылками разного вида."""
    found = _ID.search(url)
    return found.group(1) if found else None


def classify(error: str) -> str:
    return next((name for text, name in _CLASSES if text in error), "transient")


def options(proxy: str, **extra) -> dict:
    """proxy: адрес выхода, пустая строка — напрямую."""
    return {
        "format": FORMAT,
        "format_sort": FORMAT_SORT,
        "proxy": proxy,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        **extra,
    }


def resolve(url: str, proxy: str) -> dict:
    """Метаданные и ссылки на потоки без скачивания."""
    with yt_dlp.YoutubeDL(options(proxy)) as ydl:
        return ydl.extract_info(url, download=False)
