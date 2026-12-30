"""Правила узла скачивания из README. Каждое проверяется живыми тестами в tests/."""

import re

import yt_dlp

# «720p» — это меньшая сторона кадра: у вертикального ролика 480x854 высота больше 720, но это 480p.
ALLOWED = "[height>=720][width>=720]"
FORMAT = f"bv*{ALLOWED}+ba/b{ALLOWED}"

# Предпочтение кодека. Если нужного у ролика нет, берётся ближайший, задача не отклоняется.
CODECS = {
    "av01": [],  # самый компактный, yt-dlp предпочитает его сам
    "vp9": ["vcodec:vp9"],
    "h264": ["vcodec:h264", "acodec:aac"],  # самый совместимый, вместе со звуком AAC даёт обычный MP4
}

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


def options(proxy: str, resolution: int | None = 720, codec: str = "av01", sidecars: bool = False, **extra) -> dict:
    """Профиль загрузки в настройках yt-dlp.

    proxy: адрес выхода, пустая строка — напрямую.
    resolution: 720 — наименьшее из допустимых; больше — лучшее не выше него; None — лучшее из доступного.
    sidecars: сохранить рядом метаданные, обложку и авторские субтитры.
    """
    return {
        "format": FORMAT,
        "format_sort": ([f"res:{resolution}"] if resolution else []) + CODECS[codec],
        "writeinfojson": sidecars,
        "writethumbnail": sidecars,
        "writesubtitles": sidecars,
        "proxy": proxy,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        **extra,
    }


def resolve(url: str, proxy: str, **profile) -> dict:
    """Метаданные и ссылки на потоки без скачивания."""
    with yt_dlp.YoutubeDL(options(proxy, **profile)) as ydl:
        return ydl.extract_info(url, download=False)
