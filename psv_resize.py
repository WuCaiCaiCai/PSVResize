from __future__ import annotations

import json
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    import tkinter as tk
    from tkinter import filedialog

    TK_AVAILABLE = True
except Exception:
    TK_AVAILABLE = False


VIDEO_EXTENSIONS = {
    ".mp4",
    ".mkv",
    ".avi",
    ".mov",
    ".wmv",
    ".flv",
    ".m4v",
    ".ts",
    ".m2ts",
    ".webm",
}

AUDIO_EXTENSIONS = {
    ".flac",
    ".wav",
    ".aif",
    ".aiff",
    ".ape",
    ".m4a",
    ".mp3",
    ".ogg",
    ".opus",
    ".wma",
}

COVER_FILENAMES = [
    "cover.jpg",
    "cover.jpeg",
    "cover.png",
    "folder.jpg",
    "folder.jpeg",
    "folder.png",
]

COVER_SCALE_FILTER = "scale='min(800,iw)':'min(800,ih)':force_original_aspect_ratio=decrease"

SUBTITLE_EXTENSIONS = [".ass", ".ssa", ".srt", ".vtt"]
TEXT_SUBTITLE_CODECS = {"ass", "ssa", "subrip", "srt", "mov_text", "webvtt", "text"}
MAX_AUTO_CROP_FRACTION = 0.12
SUBTITLE_SUFFIX_DELIMITERS = " ._-[]()"
TITLE_IGNORED_TOKENS = {
    "aac",
    "ass",
    "av1",
    "bd",
    "bdrip",
    "big5",
    "chs",
    "cht",
    "eng",
    "flac",
    "gb",
    "hevc",
    "jpsc",
    "jptc",
    "ma10p",
    "opus",
    "srt",
    "ssa",
    "sub",
    "subrip",
    "tc",
    "vtt",
    "web",
    "webrip",
    "x264",
    "x265",
    "zh",
    "zho",
}


@dataclass(frozen=True)
class QualityPreset:
    label: str
    x264_preset: str
    crf: int
    maxrate: str
    bufsize: str
    audio_bitrate: str
    nvenc_preset: str
    nvenc_cq: int
    amf_quality: str
    amf_qp_i: int
    amf_qp_p: int
    amf_qp_b: int
    qsv_preset: str
    qsv_global_quality: int


@dataclass(frozen=True)
class StreamInfo:
    absolute_index: int
    relative_index: int
    codec_type: str
    codec_name: str
    language: str
    title: str
    channels: int | None
    is_default: bool


@dataclass(frozen=True)
class SubtitleChoice:
    mode: str
    label: str
    path: Path | None = None
    stream: StreamInfo | None = None
    series_key: str | None = None
    priority: int = 0


@dataclass(frozen=True)
class ExternalSubtitleCandidate:
    path: Path
    score: int
    same_episode: bool


@dataclass(frozen=True)
class SessionSettings:
    preset: QualityPreset
    frame_mode: str
    resolution: tuple[int, int, str]
    subtitle_margin: int
    external_ass_mode: str
    encoder_key: str
    encoder_label: str
    series_title: str | None
    audio_enhance: str | None = None  # None=不处理 "loudnorm"=响度归一化 数字字符串=+XdB固定提升


@dataclass(frozen=True)
class MusicSettings:
    bitrate: str
    bitrate_label: str
    cover_mode: str
    overwrite: bool


@dataclass(frozen=True)
class SeriesSubtitleOption:
    series_key: str
    label: str
    count: int
    priority: int


QUALITY_PRESETS = {
    "1": QualityPreset("高质量", "slow", 20, "2500k", "5000k", "128k", "p5", 20, "quality", 18, 20, 22, "slower", 20),
    "2": QualityPreset("中等", "medium", 23, "1800k", "3600k", "112k", "p4", 23, "balanced", 21, 23, 25, "medium", 23),
    "3": QualityPreset("极速小体积", "superfast", 30, "650k", "1300k", "64k", "p1", 31, "speed", 29, 31, 34, "veryfast", 31),
}

FRAME_MODES = {
    "1": "pad",
    "2": "crop",
}

RESOLUTION_PRESETS = {
    "1": (960, 544, "960x544"),
    "2": (960, 540, "960x540"),
}

MUSIC_PRESETS = {
    "1": ("128k", "128 kbps（约 3-5 MB/首，推荐）"),
    "2": ("96k", "96 kbps（约 2.5-3.5 MB/首，体积最小）"),
    "3": ("160k", "160 kbps（约 4.5-5.5 MB/首，音质更好）"),
    "4": ("192k", "192 kbps（约 6 MB/首）"),
    "5": ("320k", "320 kbps（约 10 MB/首，最高音质）"),
}

MUSIC_COVER_MODES = {
    "1": "normalize",
    "2": "preserve",
    "3": "none",
}

MUSIC_COVER_MODE_LABELS = {
    "normalize": "自动内嵌并规范为 ≤800px Baseline JPEG",
    "preserve": "原样内嵌，不缩放",
    "none": "不内嵌封面",
}

MUSIC_COVER_KIND_LABELS = {
    "embedded": "源文件内嵌封面",
    "external": "外部封面文件",
    None: "无",
}

ENCODER_LABELS = {
    "libx264": "CPU x264",
    "h264_nvenc": "NVIDIA NVENC",
    "h264_amf": "AMD AMF",
    "h264_qsv": "Intel QSV",
}

EXTERNAL_ASS_MODES = {
    "1": "preserve",
    "2": "force_margin",
}

EXTERNAL_ASS_MODE_LABELS = {
    "preserve": "自动保留外挂 ASS/SSA 原样式和位置",
    "force_margin": "强制统一外挂 ASS/SSA 到底部",
}
SERIES_AUTO_EXTERNAL_KEY = "__series_auto_external__"


def print_header() -> None:
    print("=" * 68)
    print("PSV 媒体工具")
    print("1. 视频压缩：输出 PSV 兼容 MP4（H.264 + AAC），支持轨道选择、字幕烧录和 GPU 编码。")
    print("2. 音乐转换：输出 PSV 兼容 MP3，自动内嵌规范封面，体积可选。")
    print("=" * 68)


def find_tool(name: str) -> str | None:
    local_candidate = Path(__file__).with_name(f"{name}.exe")
    if local_candidate.exists():
        return str(local_candidate)
    return shutil.which(name)


def choose_directory_dialog(title: str, must_exist: bool) -> Path | None:
    if not TK_AVAILABLE:
        return None

    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    selected = filedialog.askdirectory(title=title, mustexist=must_exist)
    root.destroy()
    if not selected:
        return None
    return Path(selected)


def choose_input_directory(title: str = "选择要压缩的视频目录") -> Path | None:
    selected = choose_directory_dialog(title, must_exist=True)
    if selected:
        return selected

    raw = input("输入目录路径（可直接拖入窗口后回车）：").strip().strip('"')
    if not raw:
        return None
    path = Path(raw)
    if not path.is_dir():
        print(f"目录不存在：{path}")
        return None
    return path


def choose_output_directory(input_dir: Path) -> Path:
    print()
    print("接下来选择输出目录。")
    print("如果取消选择，将在输入目录下自动创建 `psv_output` 文件夹。")
    selected = choose_directory_dialog("选择输出目录（取消则使用默认）", must_exist=False)
    if selected:
        selected.mkdir(parents=True, exist_ok=True)
        return selected

    default_dir = input_dir / "psv_output"
    default_dir.mkdir(parents=True, exist_ok=True)
    return default_dir


def ask_choice(prompt: str, choices: dict[str, Any], default: str) -> str:
    while True:
        answer = input(prompt).strip() or default
        if answer in choices:
            return answer
        print("输入无效，请重新输入。")


def ask_int(prompt: str, default: int, min_value: int, max_value: int) -> int:
    while True:
        raw = input(prompt).strip()
        if not raw:
            return default
        if raw.isdigit():
            value = int(raw)
            if min_value <= value <= max_value:
                return value
        print(f"请输入 {min_value} 到 {max_value} 之间的整数。")


def ask_resolution() -> tuple[int, int, str]:
    print()
    print("输出分辨率：")
    print("1. 960x544  PSV 原生分辨率")
    print("2. 960x540  轻微上下裁切")
    print("3. 自定义分辨率")
    choice = input("请选择 [1/2/3，默认 1]：").strip() or "1"

    if choice in RESOLUTION_PRESETS:
        return RESOLUTION_PRESETS[choice]

    if choice != "3":
        print("输入无效，已使用默认 960x544。")
        return RESOLUTION_PRESETS["1"]

    while True:
        raw = input("输入宽x高，例如 960x544：").strip().lower()
        if "x" not in raw:
            print("格式不对，请输入类似 960x544。")
            continue
        width_text, height_text = raw.split("x", 1)
        if not width_text.isdigit() or not height_text.isdigit():
            print("宽高必须是整数。")
            continue
        width = int(width_text)
        height = int(height_text)
        if width < 160 or height < 160 or width % 2 != 0 or height % 2 != 0:
            print("宽高需要是大于等于 160 的偶数。")
            continue
        return width, height, f"{width}x{height}"


def natural_key(text: str) -> list[Any]:
    parts = re.split(r"(\d+)", text.casefold())
    return [int(part) if part.isdigit() else part for part in parts]


def extract_generic_episode_number(name: str) -> int | None:
    tokens = [token for token in re.split(r"[^0-9a-z\u4e00-\u9fff]+", name.casefold()) if token]
    for index, token in enumerate(tokens):
        if not token.isdigit() or len(token) > 3:
            continue
        if index > 0 and tokens[index - 1].isdigit() and len(tokens[index - 1]) == 1:
            continue
        if index + 1 < len(tokens) and tokens[index + 1].isdigit() and len(tokens[index + 1]) == 1:
            continue
        return int(token)
    return None


def extract_episode_number(path: Path) -> int | None:
    name = path.stem
    lowered = name.casefold()

    season_episode_patterns = [
        re.search(r"s(\d{1,2})\D*e(\d{1,3})", lowered),
        re.search(r"season\D*(\d{1,2})\D*episode\D*(\d{1,3})", lowered),
        re.search(r"第\D*(\d{1,3})\D*[季部]\D*第\D*(\d{1,3})\D*[集话話]", lowered),
    ]
    for match in season_episode_patterns:
        if match:
            return int(match.group(2))

    episode_patterns = [
        re.search(r"(?:^|\D)ep?[\s._-]*(\d{1,3})(?:\D|$)", lowered),
        re.search(r"第\D*(\d{1,3})\D*[集话話]", lowered),
    ]
    for match in episode_patterns:
        if match:
            return int(match.group(1))

    return extract_generic_episode_number(name)


def extract_episode_sort_key(path: Path) -> tuple[Any, ...]:
    name = path.stem
    lowered = name.casefold()

    season_episode_patterns = [
        re.search(r"s(\d{1,2})\D*e(\d{1,3})", lowered),
        re.search(r"season\D*(\d{1,2})\D*episode\D*(\d{1,3})", lowered),
        re.search(r"第\D*(\d{1,3})\D*[季部]\D*第\D*(\d{1,3})\D*[集话話]", lowered),
    ]
    for match in season_episode_patterns:
        if match:
            return (0, int(match.group(1)), int(match.group(2)), natural_key(name))

    episode_number = extract_episode_number(path)
    if episode_number is not None:
        return (1, episode_number, natural_key(name))

    return (2, natural_key(name))


def parse_ratio(value: str | None) -> float | None:
    if not value or value in {"0:1", "N/A"}:
        return None
    if ":" in value:
        numerator_text, denominator_text = value.split(":", 1)
    elif "/" in value:
        numerator_text, denominator_text = value.split("/", 1)
    else:
        return None

    try:
        numerator = float(numerator_text)
        denominator = float(denominator_text)
    except ValueError:
        return None

    if denominator == 0:
        return None
    return numerator / denominator


def get_source_aspect_ratio(probe_data: dict[str, Any]) -> float | None:
    video_stream = next((stream for stream in probe_data.get("streams", []) if stream.get("codec_type") == "video"), None)
    if not video_stream:
        return None

    display_aspect = parse_ratio(str(video_stream.get("display_aspect_ratio", "")))
    if display_aspect:
        return display_aspect

    width = int(video_stream.get("width") or 0)
    height = int(video_stream.get("height") or 0)
    if width <= 0 or height <= 0:
        return None

    sample_aspect = parse_ratio(str(video_stream.get("sample_aspect_ratio", ""))) or 1.0
    return (width * sample_aspect) / height


def should_use_safe_fit(probe_data: dict[str, Any], target_width: int, target_height: int) -> bool:
    source_aspect = get_source_aspect_ratio(probe_data)
    if not source_aspect:
        return False

    target_aspect = target_width / target_height
    crop_fraction = 1 - min(source_aspect, target_aspect) / max(source_aspect, target_aspect)
    return crop_fraction > MAX_AUTO_CROP_FRACTION


def normalize_text_token(text: str) -> str:
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]+", " ", text.casefold()).strip()


def compact_text_token(text: str) -> str:
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", text.casefold())


def subtitle_language_key(*values: str) -> str:
    lowered = " ".join(value for value in values if value).casefold()
    normalized = normalize_text_token(lowered)
    tokens = set(normalized.split())

    if "jpsc" in tokens:
        return "jpsc"
    if "jptc" in tokens:
        return "jptc"
    if any(marker in lowered for marker in ("简体", "简中", "zh-cn", "zh_hans", "zh-hans")) or "chs" in tokens:
        return "chs"
    if any(marker in lowered for marker in ("繁体", "繁中", "zh-tw", "zh_hant", "zh-hant", "big5")) or "cht" in tokens:
        return "cht"
    if any(marker in lowered for marker in ("中文", "汉语", "国语", "chinese")) or {"chi", "zho", "zh", "cmn", "cn"} & tokens:
        return "chi"
    if any(marker in lowered for marker in ("english", "eng", "英文")) or "eng" in tokens:
        return "eng"
    return "und"


def subtitle_language_priority(*values: str) -> int:
    lowered = " ".join(value for value in values if value).casefold()
    normalized = normalize_text_token(lowered)
    tokens = set(normalized.split())

    if "jpsc" in tokens:
        return 30
    if "jptc" in tokens:
        return 10

    if any(marker in lowered for marker in ("简体", "简中", "zh-cn", "zh_hans", "zh-hans")):
        return 30
    if "chs" in tokens:
        return 30

    if any(marker in lowered for marker in ("繁体", "繁中", "zh-tw", "zh_hant", "zh-hant", "big5")):
        return 10
    if "cht" in tokens:
        return 10

    if any(marker in lowered for marker in ("中文", "汉语", "国语", "chinese")):
        return 25
    if {"chi", "zho", "zh", "cmn", "cn"} & tokens:
        return 25

    if any(marker in lowered for marker in ("english", "eng", "英文")) or "eng" in tokens:
        return 5

    return 0


def strip_bracketed_segments(text: str) -> str:
    return re.sub(r"\[[^\]]*\]|\([^\)]*\)|\{[^}]*\}|【[^】]*】|（[^）]*）", " ", text)


def is_ignored_title_token(token: str, episode_number: int | None) -> bool:
    if not token:
        return True
    if token in TITLE_IGNORED_TOKENS:
        return True
    if episode_number is not None and token.isdigit() and int(token) == episode_number:
        return True
    if re.fullmatch(r"\d{3,4}p", token):
        return True
    if re.fullmatch(r"\d{3,4}x\d{3,4}", token):
        return True
    if re.fullmatch(r"\d+(?:bit|ch)", token):
        return True
    if re.fullmatch(r"(?:ep|e|ova|oad|oads|sp|ncop|nced)\d*", token):
        return True
    if re.fullmatch(r"s\d{1,2}", token):
        return True
    return False


def extract_release_group_token(path: Path) -> str:
    match = re.match(r"^\s*[\[\(（【]([^\]\)）】]+)[\]\)）】]", path.stem)
    if not match:
        return ""
    return normalize_text_token(match.group(1))


def extract_series_title_signature(path: Path) -> tuple[str, str]:
    episode_number = extract_episode_number(path)
    stripped = strip_bracketed_segments(path.stem)
    tokens = [
        token
        for token in re.findall(r"[0-9a-z\u4e00-\u9fff]+", stripped.casefold())
        if not is_ignored_title_token(token, episode_number)
    ]
    normalized = " ".join(tokens).strip()
    compact = "".join(tokens)
    if compact:
        return normalized, compact

    fallback = normalize_text_token(stripped) or normalize_text_token(path.stem)
    return fallback, compact_text_token(fallback)


def estimate_title_match_score(video_file: Path, subtitle_path: Path) -> int:
    video_title, video_compact = extract_series_title_signature(video_file)
    subtitle_title, subtitle_compact = extract_series_title_signature(subtitle_path)
    if not video_compact or not subtitle_compact:
        return 0

    if video_compact == subtitle_compact:
        return 100

    if len(video_compact) >= 6 and len(subtitle_compact) >= 6:
        if video_compact in subtitle_compact or subtitle_compact in video_compact:
            return 90

    video_tokens = set(video_title.split())
    subtitle_tokens = set(subtitle_title.split())
    if not video_tokens or not subtitle_tokens:
        return 0

    overlap = video_tokens & subtitle_tokens
    if len(overlap) < 2:
        return 0

    coverage = max(len(overlap) / len(video_tokens), len(overlap) / len(subtitle_tokens))
    if coverage < 0.6:
        return 0
    return int(coverage * 80)


def should_confirm_subtitle_match(
    video_file: Path,
    subtitle_path: Path,
    score: int,
    confirmation_cache: dict[tuple[Path, Path], bool],
    bulk_confirmation_state: dict[str, bool] | None = None,
) -> bool:
    cache_key = (video_file.resolve(), subtitle_path.resolve())
    if cache_key in confirmation_cache:
        return confirmation_cache[cache_key]

    if bulk_confirmation_state is not None and bulk_confirmation_state.get("accept_all_fuzzy_matches"):
        confirmation_cache[cache_key] = True
        return True

    video_title, _ = extract_series_title_signature(video_file)
    subtitle_title, _ = extract_series_title_signature(subtitle_path)
    video_episode = extract_episode_number(video_file)
    subtitle_episode = extract_episode_number(subtitle_path)

    if bulk_confirmation_state is not None and not bulk_confirmation_state.get("bulk_prompted"):
        print()
        print("检测到多条高分匹配的外挂字幕。")
        bulk_accept = ask_choice(
            "是否默认接受全部这类高分匹配字幕？[y=全部接受/n=逐条确认，默认 y]：",
            {"y": True, "n": False},
            "y",
        ) == "y"
        bulk_confirmation_state["bulk_prompted"] = True
        bulk_confirmation_state["accept_all_fuzzy_matches"] = bulk_accept
        if bulk_accept:
            confirmation_cache[cache_key] = True
            return True

    print()
    print("检测到可能匹配的外挂字幕：")
    print(f"视频：{video_file.name}")
    print(f"字幕：{subtitle_path.name}")
    if video_title or subtitle_title:
        print(f"标题识别：{video_title or '未识别'} <-> {subtitle_title or '未识别'}")
    if video_episode is not None or subtitle_episode is not None:
        print(f"集数识别：{video_episode if video_episode is not None else '?'} <-> {subtitle_episode if subtitle_episode is not None else '?'}")
    print(f"匹配分数：{score}")

    confirmed = ask_choice(
        "是否把这个字幕加入当前视频的候选列表？[y/n，默认 y]：",
        {"y": True, "n": False},
        "y",
    ) == "y"
    confirmation_cache[cache_key] = confirmed
    return confirmed


def build_external_subtitle_signature(video_file: Path, subtitle_path: Path) -> tuple[str, str, int]:
    subtitle_stem = subtitle_path.stem
    video_stem_lower = video_file.stem.casefold()
    subtitle_stem_lower = subtitle_stem.casefold()
    series_title, compact_series_title = extract_series_title_signature(subtitle_path)
    group_key = extract_release_group_token(subtitle_path)
    language_key = subtitle_language_key(subtitle_path.name)

    if subtitle_stem_lower.startswith(video_stem_lower):
        suffix = subtitle_stem[len(video_file.stem) :].strip(" ._-[]()")
    else:
        suffix = subtitle_stem

    ext = subtitle_path.suffix.lower()
    if suffix:
        cleaned_suffix = suffix.strip()
        label = f"外挂字幕：{cleaned_suffix} ({ext.lstrip('.')})"
        base_key = compact_series_title or normalize_text_token(cleaned_suffix) or compact_text_token(cleaned_suffix)
        priority = subtitle_language_priority(cleaned_suffix, subtitle_path.name)
    else:
        label = f"外挂字幕：同名字幕 ({ext.lstrip('.')})"
        base_key = compact_series_title or "same-name"
        priority = subtitle_language_priority(subtitle_path.name)

    if not base_key and series_title:
        base_key = compact_text_token(series_title)

    key = f"external:{base_key or 'unknown'}:{group_key or 'nogroup'}:{language_key}:{ext}"
    return key, label, priority


def build_internal_subtitle_signature(stream: StreamInfo) -> tuple[str, str, int]:
    title_key = normalize_text_token(stream.title)
    language_key = normalize_text_token(stream.language)
    key = f"internal:{stream.relative_index}:{language_key}:{title_key}:{stream.codec_name.casefold()}"
    label = f"内嵌字幕：{build_stream_label(stream)}"
    priority = subtitle_language_priority(stream.language, stream.title)
    return key, label, priority


def decode_process_output(data: bytes | None) -> str:
    if not data:
        return ""

    for encoding in ("utf-8", "utf-8-sig", "gbk", "mbcs"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue

    return data.decode("utf-8", errors="replace")


def detect_video_encoders(ffmpeg_bin: str) -> set[str]:
    result = subprocess.run([ffmpeg_bin, "-hide_banner", "-encoders"], capture_output=True)
    if result.returncode != 0:
        return {"libx264"}

    output = decode_process_output(result.stdout)
    available: set[str] = set()
    for encoder_key in ENCODER_LABELS:
        pattern = rf"^\s*V\S*\s+{re.escape(encoder_key)}\s"
        if re.search(pattern, output, re.MULTILINE):
            available.add(encoder_key)

    if "libx264" not in available:
        available.add("libx264")
    return available


def resolve_auto_encoder(available_encoders: set[str]) -> str:
    for encoder_key in ("h264_nvenc", "h264_amf", "h264_qsv", "libx264"):
        if encoder_key in available_encoders:
            return encoder_key
    return "libx264"


def ask_encoder(ffmpeg_bin: str) -> tuple[str, str]:
    available_encoders = detect_video_encoders(ffmpeg_bin)

    print()
    print("视频编码器：")
    print("1. 自动  优先使用 GPU，失败时回退到 CPU")

    menu_choices: dict[str, str] = {"1": "auto"}
    next_index = 2
    for encoder_key in ("h264_nvenc", "h264_amf", "h264_qsv", "libx264"):
        if encoder_key not in available_encoders:
            continue
        print(f"{next_index}. {ENCODER_LABELS[encoder_key]}")
        menu_choices[str(next_index)] = encoder_key
        next_index += 1

    choice = ask_choice("请选择编码器 [默认 1]：", menu_choices, "1")
    selected = menu_choices[choice]
    if selected == "auto":
        resolved = resolve_auto_encoder(available_encoders)
        return resolved, f"自动 -> {ENCODER_LABELS[resolved]}"
    return selected, ENCODER_LABELS[selected]


def ask_settings(ffmpeg_bin: str) -> SessionSettings:
    print()
    print("画面模式：")
    print("1. 保留完整画面，可能出现黑边")
    print("2. 智能铺满屏幕，常规视频尽量全屏，超宽画幅自动减少裁切（推荐）")
    frame_choice = ask_choice("请选择 [1/2，默认 2]：", FRAME_MODES, "2")

    resolution = ask_resolution()

    print()
    print("压缩档位：")
    print("1. 高质量  体积更大，压制更慢")
    print("2. 中等    体积和质量更平衡（推荐）")
    print("3. 极速小体积  更偏向压小文件，速度也更快（约 2GB 电影可压到 400-600MB）")
    quality_choice = ask_choice("请选择 [1/2/3，默认 2]：", QUALITY_PRESETS, "2")

    print()
    subtitle_margin = ask_int(
        "字幕底部留白像素（用于内嵌字幕和普通外挂字幕，默认 36）：",
        default=36,
        min_value=0,
        max_value=200,
    )

    print()
    print("外挂 ASS/SSA 字幕位置：")
    print("1. 自动保留原样式和位置（推荐，适合特效字/定位字）")
    print("2. 强制统一到底部并应用上面的底边距")
    external_ass_choice = ask_choice("请选择 [1/2，默认 1]：", EXTERNAL_ASS_MODES, "1")

    encoder_key, encoder_label = ask_encoder(ffmpeg_bin)

    print()
    print("音频处理：")
    print("1. 不处理，保留原始音量")
    print("2. 固定提升 dB（推荐，同一剧集来源统一偏低时最简单可靠）")
    print("3. 响度归一化 loudnorm（多来源响度不一时更准确，稍慢）")
    audio_mode = ask_choice("请选择 [1/2/3，默认 1]：", {"1": 1, "2": 2, "3": 3}, "1")
    audio_enhance: str | None = None
    if audio_mode == "2":
        db_val = ask_int("提升多少 dB（默认 5，建议范围 3-10）：", default=5, min_value=1, max_value=20)
        audio_enhance = str(db_val)
    elif audio_mode == "3":
        audio_enhance = "loudnorm"

    print()
    same_series = ask_choice(
        "这个目录里的视频是否属于同一部剧，输出时按剧集重命名？[y/n，默认 n]：",
        {"y": True, "n": False},
        "n",
    )
    series_title: str | None = None
    if same_series == "y":
        while True:
            title = input("输入剧集名称：").strip()
            if title:
                series_title = title
                break
            print("剧集名称不能为空。")

    return SessionSettings(
        preset=QUALITY_PRESETS[quality_choice],
        frame_mode=FRAME_MODES[frame_choice],
        resolution=resolution,
        subtitle_margin=subtitle_margin,
        external_ass_mode=EXTERNAL_ASS_MODES[external_ass_choice],
        encoder_key=encoder_key,
        encoder_label=encoder_label,
        series_title=series_title,
        audio_enhance=audio_enhance,
    )


def ffprobe_json(ffprobe_bin: str, input_file: Path) -> dict[str, Any]:
    command = [
        ffprobe_bin,
        "-v",
        "error",
        "-show_streams",
        "-show_format",
        "-of",
        "json",
        str(input_file),
    ]
    result = subprocess.run(command, capture_output=True)
    if result.returncode != 0:
        return {}

    stdout_text = decode_process_output(result.stdout)
    if not stdout_text.strip():
        return {}

    try:
        return json.loads(stdout_text)
    except json.JSONDecodeError:
        return {}


LYRIC_TAG_KEYS = {"lyrics", "lyrics-xxx", "unsyncedlyrics", "unsynced lyrics"}


def _tag_pairs_hook(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """保留重复标签中的合法 UTF-8 副本（ffprobe JSON 会输出重复键，默认解析会取到最后的乱码值）。"""
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key not in result:
            result[key] = value
            continue
        existing = result[key]
        if isinstance(value, str) and "\ufffd" in value:
            continue
        if isinstance(existing, str) and "\ufffd" in existing:
            result[key] = value
    return result


def sanitize_tags(tags: dict[str, Any]) -> dict[str, str]:
    cleaned: dict[str, str] = {}
    for key, value in tags.items():
        if not isinstance(value, str) or not value or "\ufffd" in value:
            continue
        target_key = "lyrics" if key.casefold() in LYRIC_TAG_KEYS else key
        if target_key not in cleaned:
            cleaned[target_key] = value
    return cleaned


def probe_clean_tags(ffprobe_bin: str, input_file: Path) -> dict[str, str]:
    """读取格式标签，剔除含非法字节（GBK 等）的重复项，返回可安全写入 ID3 的标签。"""
    command = [ffprobe_bin, "-v", "error", "-show_format", "-of", "json", str(input_file)]
    result = subprocess.run(command, capture_output=True)
    if result.returncode != 0:
        return {}

    text = result.stdout.decode("utf-8", errors="replace")
    if not text.strip():
        return {}

    try:
        data = json.loads(text, object_pairs_hook=_tag_pairs_hook)
    except json.JSONDecodeError:
        return {}

    return sanitize_tags(data.get("format", {}).get("tags", {}))


def get_streams(probe_data: dict[str, Any], codec_type: str) -> list[StreamInfo]:
    streams: list[StreamInfo] = []
    relative_index = 0
    for stream in probe_data.get("streams", []):
        if stream.get("codec_type") != codec_type:
            continue

        tags = stream.get("tags", {})
        disposition = stream.get("disposition", {})
        streams.append(
            StreamInfo(
                absolute_index=int(stream.get("index", 0)),
                relative_index=relative_index,
                codec_type=codec_type,
                codec_name=str(stream.get("codec_name", "unknown")),
                language=str(tags.get("language", "und")),
                title=str(tags.get("title", "")).strip(),
                channels=int(stream.get("channels")) if stream.get("channels") else None,
                is_default=bool(disposition.get("default")),
            )
        )
        relative_index += 1
    return streams


def build_stream_label(stream: StreamInfo) -> str:
    parts = [f"流#{stream.absolute_index}", stream.codec_name]
    if stream.channels:
        parts.append(f"{stream.channels}ch")
    if stream.language and stream.language != "und":
        parts.append(f"lang={stream.language}")
    if stream.title:
        parts.append(stream.title)
    if stream.is_default:
        parts.append("默认")
    return " | ".join(parts)


def choose_audio_stream(video_file: Path, audio_streams: list[StreamInfo]) -> StreamInfo | None:
    if not audio_streams:
        print("音轨：未找到，输出将不包含音频。")
        return None

    if len(audio_streams) == 1:
        selected = audio_streams[0]
        print(f"音轨：自动使用 {build_stream_label(selected)}")
        return selected

    print()
    print(f"{video_file.name} 的音轨：")
    print("0. 不输出音频")

    menu: dict[str, StreamInfo | None] = {"0": None}
    default_choice = "1"
    for idx, stream in enumerate(audio_streams, start=1):
        if stream.is_default:
            default_choice = str(idx)
        print(f"{idx}. {build_stream_label(stream)}")
        menu[str(idx)] = stream

    choice = ask_choice(f"选择音轨 [默认 {default_choice}]：", menu, default_choice)
    return menu[choice]


def list_subtitle_files(directory: Path) -> list[Path]:
    return sorted(
        [
            path.resolve()
            for path in directory.rglob("*")
            if path.is_file() and path.suffix.lower() in SUBTITLE_EXTENSIONS
        ],
        key=lambda path: (
            len(path.relative_to(directory).parts),
            len(path.name),
            path.name.casefold(),
        ),
    )


def sort_external_subtitles(video_file: Path, subtitle_paths: list[Path]) -> list[Path]:
    exact_name = {video_file.with_suffix(ext).resolve() for ext in SUBTITLE_EXTENSIONS}
    return sorted(
        set(subtitle_paths),
        key=lambda path: (
            0 if path in exact_name else 1,
            0 if path.stem.casefold() == video_file.stem.casefold() else 1,
            len(path.relative_to(video_file.parent.resolve()).parts) if path.is_relative_to(video_file.parent.resolve()) else 999,
            len(path.name),
            path.name.casefold(),
        ),
    )


def find_strong_external_subtitle_matches(video_file: Path, subtitle_files: list[Path]) -> list[Path]:
    matches: list[Path] = []
    for subtitle_ext in SUBTITLE_EXTENSIONS:
        exact = video_file.with_suffix(subtitle_ext).resolve()
        if exact.exists():
            matches.append(exact)

    video_stem = video_file.stem.casefold()
    for candidate in subtitle_files:
        candidate_stem = candidate.stem.casefold()
        if candidate_stem == video_stem:
            matches.append(candidate)
            continue
        if not candidate_stem.startswith(video_stem):
            continue
        next_char = candidate_stem[len(video_stem) : len(video_stem) + 1]
        if next_char and next_char in SUBTITLE_SUFFIX_DELIMITERS:
            matches.append(candidate)

    return sort_external_subtitles(video_file, matches)


def find_episode_external_subtitle_candidates(
    video_file: Path,
    subtitle_files: list[Path],
    excluded_paths: set[Path] | None = None,
    min_score: int = 0,
) -> list[ExternalSubtitleCandidate]:
    excluded_paths = excluded_paths or set()
    video_episode = extract_episode_number(video_file)
    if video_episode is None:
        return []

    candidates: list[ExternalSubtitleCandidate] = []
    for candidate in subtitle_files:
        if candidate in excluded_paths:
            continue
        subtitle_episode = extract_episode_number(candidate)
        if subtitle_episode != video_episode:
            continue
        score = estimate_title_match_score(video_file, candidate)
        if score < min_score:
            continue
        candidates.append(ExternalSubtitleCandidate(path=candidate, score=score, same_episode=True))

    return sorted(
        candidates,
        key=lambda item: (
            -item.score,
            len(item.path.relative_to(video_file.parent.resolve()).parts) if item.path.is_relative_to(video_file.parent.resolve()) else 999,
            len(item.path.name),
            item.path.name.casefold(),
        ),
    )


def resolve_external_subtitles_for_video(
    video_file: Path,
    subtitle_files: list[Path],
    confirmation_cache: dict[tuple[Path, Path], bool],
    bulk_confirmation_state: dict[str, bool],
) -> list[Path]:
    selected_paths = find_strong_external_subtitle_matches(video_file, subtitle_files)
    excluded_paths = set(selected_paths)

    for candidate in find_episode_external_subtitle_candidates(video_file, subtitle_files, excluded_paths=excluded_paths, min_score=60):
        if should_confirm_subtitle_match(
            video_file,
            candidate.path,
            candidate.score,
            confirmation_cache,
            bulk_confirmation_state=bulk_confirmation_state,
        ):
            selected_paths.append(candidate.path)
            excluded_paths.add(candidate.path)

    return sort_external_subtitles(video_file, selected_paths)


def format_subtitle_path(path: Path, base_directory: Path) -> str:
    try:
        return str(path.relative_to(base_directory))
    except ValueError:
        return path.name


def choose_manual_external_subtitle(
    video_file: Path,
    subtitle_files: list[Path],
    used_paths: set[Path],
) -> Path | None:
    available_paths = [path for path in subtitle_files if path not in used_paths]
    if not available_paths:
        available_paths = list(subtitle_files)
    if not available_paths:
        return None

    episode_candidates = find_episode_external_subtitle_candidates(video_file, available_paths, min_score=0)
    episode_candidate_paths = {candidate.path for candidate in episode_candidates}
    other_candidates = sorted(
        [path for path in available_paths if path not in episode_candidate_paths],
        key=lambda path: (
            -estimate_title_match_score(video_file, path),
            len(path.name),
            path.name.casefold(),
        ),
    )

    ordered_candidates = episode_candidates + [
        ExternalSubtitleCandidate(
            path=path,
            score=estimate_title_match_score(video_file, path),
            same_episode=False,
        )
        for path in other_candidates
    ]
    if not ordered_candidates:
        return None

    print()
    print(f"{video_file.name} 未自动匹配到外挂字幕。")
    print("0. 跳过，本集不烧录外挂字幕")
    menu: dict[str, Path | None] = {"0": None}
    default_choice = "0"
    base_directory = video_file.parent.resolve()

    for index, candidate in enumerate(ordered_candidates, start=1):
        menu[str(index)] = candidate.path
        tags: list[str] = []
        if candidate.same_episode:
            tags.append("同集")
        if candidate.score > 0:
            tags.append(f"score={candidate.score}")
        print(f"{index}. {format_subtitle_path(candidate.path, base_directory)}{' [' + ', '.join(tags) + ']' if tags else ''}")
        if default_choice == "0" and candidate.same_episode:
            default_choice = str(index)

    choice = ask_choice(f"为这一集手动选择字幕 [默认 {default_choice}]：", menu, default_choice)
    return menu[choice]


def complete_missing_external_subtitle_matches(
    videos: list[Path],
    external_cache: dict[Path, list[Path]],
    subtitle_files_by_directory: dict[Path, list[Path]],
) -> None:
    missing_videos = [video_file for video_file in videos if not external_cache.get(video_file)]
    if not missing_videos:
        return

    available_for_missing = [
        video_file
        for video_file in missing_videos
        if subtitle_files_by_directory.get(video_file.parent.resolve())
    ]
    if not available_for_missing:
        return

    print()
    print("以下视频未自动匹配到外挂字幕：")
    for video_file in available_for_missing:
        print(f" - {video_file.name}")

    should_fill = ask_choice(
        "是否现在为这些未匹配集数手动指定外挂字幕？[y/n，默认 y]：",
        {"y": True, "n": False},
        "y",
    ) == "y"
    if not should_fill:
        return

    used_paths = {path for paths in external_cache.values() for path in paths}
    for video_file in available_for_missing:
        directory = video_file.parent.resolve()
        selected = choose_manual_external_subtitle(video_file, subtitle_files_by_directory[directory], used_paths)
        if selected:
            external_cache[video_file] = sort_external_subtitles(video_file, [selected])
            used_paths.add(selected)


def build_external_subtitle_cache(videos: list[Path]) -> dict[Path, list[Path]]:
    confirmation_cache: dict[tuple[Path, Path], bool] = {}
    bulk_confirmation_state: dict[str, bool] = {}
    subtitle_files_by_directory: dict[Path, list[Path]] = {}
    external_cache: dict[Path, list[Path]] = {}

    for video_file in videos:
        directory = video_file.parent.resolve()
        if directory not in subtitle_files_by_directory:
            subtitle_files_by_directory[directory] = list_subtitle_files(directory)
        external_cache[video_file] = resolve_external_subtitles_for_video(
            video_file,
            subtitle_files_by_directory[directory],
            confirmation_cache,
            bulk_confirmation_state,
        )

    complete_missing_external_subtitle_matches(videos, external_cache, subtitle_files_by_directory)
    return external_cache


def collect_subtitle_choices(
    video_file: Path,
    probe_data: dict[str, Any],
    external_subtitles: list[Path] | None = None,
) -> tuple[list[SubtitleChoice], bool]:
    choices: list[SubtitleChoice] = []

    if external_subtitles is None:
        external_subtitles = resolve_external_subtitles_for_video(
            video_file,
            list_subtitle_files(video_file.parent.resolve()),
            confirmation_cache={},
            bulk_confirmation_state={},
        )

    for path in external_subtitles:
        series_key, label, priority = build_external_subtitle_signature(video_file, path)
        choices.append(
            SubtitleChoice(
                mode="external",
                label=label,
                path=path,
                series_key=series_key,
                priority=priority,
            )
        )

    all_internal_subtitles = get_streams(probe_data, "subtitle")
    unsupported_internal_subtitles = False
    for stream in all_internal_subtitles:
        if stream.codec_name.lower() not in TEXT_SUBTITLE_CODECS:
            unsupported_internal_subtitles = True
            continue
        series_key, label, priority = build_internal_subtitle_signature(stream)
        choices.append(
            SubtitleChoice(
                mode="internal",
                label=label,
                stream=stream,
                series_key=series_key,
                priority=priority,
            )
        )

    return choices, unsupported_internal_subtitles


def choose_subtitle(
    video_file: Path,
    probe_data: dict[str, Any],
    external_subtitles: list[Path] | None = None,
) -> SubtitleChoice:
    available_choices, unsupported_internal_subtitles = collect_subtitle_choices(
        video_file,
        probe_data,
        external_subtitles=external_subtitles,
    )

    print()
    print(f"{video_file.name} 的字幕：")
    print("0. 不烧录字幕")

    menu: dict[str, SubtitleChoice] = {"0": SubtitleChoice(mode="none", label="不烧录字幕")}
    default_choice = "0"
    next_index = 1

    for choice in available_choices:
        menu[str(next_index)] = choice
        print(f"{next_index}. {choice.label}")
        if choice.priority >= 30 and default_choice == "0":
            default_choice = str(next_index)
        elif choice.mode == "external" and choice.path and choice.path.stem.lower() == video_file.stem.lower():
            default_choice = str(next_index)
        elif choice.mode == "internal" and choice.stream and default_choice == "0" and choice.stream.is_default:
            default_choice = str(next_index)
        next_index += 1

    if unsupported_internal_subtitles:
        print("检测到图片型内嵌字幕，当前脚本不提供该类字幕烧录选择。")

    if len(menu) == 1:
        print("字幕：未找到可烧录字幕。")
        return menu["0"]

    if len(menu) == 2 and default_choice != "0":
        selected = menu[default_choice]
        print(f"字幕：自动使用 {selected.label}")
        return selected

    choice = ask_choice(f"选择字幕 [默认 {default_choice}]：", menu, default_choice)
    return menu[choice]


def select_best_external_subtitle_choice(choices: list[SubtitleChoice]) -> SubtitleChoice | None:
    external_choices = [choice for choice in choices if choice.mode == "external" and choice.path]
    if not external_choices:
        return None

    return sorted(
        external_choices,
        key=lambda choice: (
            -choice.priority,
            len(choice.path.name) if choice.path else 9999,
            choice.path.name.casefold() if choice.path else "",
        ),
    )[0]


def choose_series_subtitle(
    videos: list[Path],
    probe_cache: dict[Path, dict[str, Any]],
    external_subtitle_cache: dict[Path, list[Path]] | None = None,
) -> str | None:
    aggregated: dict[str, SeriesSubtitleOption] = {}
    unsupported_found = False
    external_auto_count = 0

    for video_file in videos:
        choices, unsupported = collect_subtitle_choices(
            video_file,
            probe_cache.get(video_file, {}),
            external_subtitles=(external_subtitle_cache or {}).get(video_file),
        )
        unsupported_found = unsupported_found or unsupported
        if select_best_external_subtitle_choice(choices):
            external_auto_count += 1

        seen_keys: set[str] = set()
        for choice in choices:
            if not choice.series_key or choice.series_key in seen_keys:
                continue
            seen_keys.add(choice.series_key)

            current = aggregated.get(choice.series_key)
            if current is None:
                aggregated[choice.series_key] = SeriesSubtitleOption(
                    series_key=choice.series_key,
                    label=choice.label,
                    count=1,
                    priority=choice.priority,
                )
            else:
                aggregated[choice.series_key] = SeriesSubtitleOption(
                    series_key=current.series_key,
                    label=current.label,
                    count=current.count + 1,
                    priority=max(current.priority, choice.priority),
                )

    print()
    print("已扫描整个剧集目录的字幕来源。")
    if unsupported_found:
        print("检测到部分图片型内嵌字幕，它们不会出现在全局候选列表中。")

    if not aggregated:
        print("整个目录都没有找到可烧录字幕，将默认不烧录字幕。")
        return None

    options = sorted(
        aggregated.values(),
        key=lambda item: (-item.priority, -item.count, item.label.casefold()),
    )
    if external_auto_count:
        options.insert(
            0,
            SeriesSubtitleOption(
                series_key=SERIES_AUTO_EXTERNAL_KEY,
                label="外挂字幕：自动使用每集已匹配字幕",
                count=external_auto_count,
                priority=100,
            ),
        )

    print("全局字幕候选：")
    print("0. 不烧录字幕")
    menu: dict[str, str | None] = {"0": None}

    default_choice = "1"
    for idx, option in enumerate(options, start=1):
        menu[str(idx)] = option.series_key
        coverage = f"{option.count}/{len(videos)} 集"
        print(f"{idx}. {option.label} [{coverage}]")
        if idx == 1:
            default_choice = str(idx)

    choice = ask_choice(f"选择整个剧集默认字幕 [默认 {default_choice}]：", menu, default_choice)
    return menu[choice]


def resolve_series_subtitle(
    video_file: Path,
    probe_data: dict[str, Any],
    series_key: str | None,
    external_subtitles: list[Path] | None = None,
) -> SubtitleChoice:
    if not series_key:
        return SubtitleChoice(mode="none", label="不烧录字幕")

    choices, _ = collect_subtitle_choices(video_file, probe_data, external_subtitles=external_subtitles)
    if series_key == SERIES_AUTO_EXTERNAL_KEY:
        selected = select_best_external_subtitle_choice(choices)
        if selected:
            return selected
        return SubtitleChoice(mode="none", label="本集未找到已匹配的外挂字幕")

    for choice in choices:
        if choice.series_key == series_key:
            return choice

    return SubtitleChoice(mode="none", label="本集未找到所选字幕")


def parse_fps(stream: dict[str, Any]) -> float | None:
    value = stream.get("avg_frame_rate") or stream.get("r_frame_rate")
    if not value or value in {"0/0", "N/A"}:
        return None
    if "/" in value:
        numerator, denominator = value.split("/", 1)
        try:
            numerator_value = float(numerator)
            denominator_value = float(denominator)
        except ValueError:
            return None
        if denominator_value == 0:
            return None
        return numerator_value / denominator_value
    try:
        return float(value)
    except ValueError:
        return None


def escape_filter_path(path: Path) -> str:
    value = path.resolve().as_posix()
    value = value.replace(":", r"\:")
    value = value.replace("'", r"\'")
    value = value.replace("[", r"\[")
    value = value.replace("]", r"\]")
    value = value.replace(",", r"\,")
    return value


def is_styled_external_subtitle(path: Path) -> bool:
    return path.suffix.lower() in {".ass", ".ssa"}


def build_filter_chain(
    input_file: Path,
    probe_data: dict[str, Any],
    frame_mode: str,
    width: int,
    height: int,
    subtitle_choice: SubtitleChoice,
    subtitle_margin: int,
    external_ass_mode: str,
) -> tuple[str, str]:
    filters: list[str] = []
    if frame_mode == "crop" and not should_use_safe_fit(probe_data, width, height):
        filters.append(f"scale={width}:{height}:force_original_aspect_ratio=increase")
        filters.append(f"crop={width}:{height}")
    else:
        filters.append(f"scale={width}:{height}:force_original_aspect_ratio=decrease")
        filters.append(f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black")

    filters.append("setsar=1")

    video_stream = next((stream for stream in probe_data.get("streams", []) if stream.get("codec_type") == "video"), {})
    fps = parse_fps(video_stream)
    if fps and fps > 30.0:
        filters.append("fps=30000/1001")

    force_style = f"Alignment=2,MarginV={subtitle_margin}"

    if subtitle_choice.mode == "external" and subtitle_choice.path:
        escaped = escape_filter_path(subtitle_choice.path)
        if is_styled_external_subtitle(subtitle_choice.path) and external_ass_mode == "preserve":
            filters.append(f"subtitles='{escaped}'")
            return ",".join(filters), f"{subtitle_choice.label}（保留原样式/位置）"
        filters.append(f"subtitles='{escaped}':force_style='{force_style}'")
        if is_styled_external_subtitle(subtitle_choice.path):
            return ",".join(filters), f"{subtitle_choice.label}（已统一到底部）"
        return ",".join(filters), subtitle_choice.label

    if subtitle_choice.mode == "internal" and subtitle_choice.stream:
        escaped = escape_filter_path(input_file)
        filters.append(
            f"subtitles='{escaped}':si={subtitle_choice.stream.relative_index}:force_style='{force_style}'"
        )
        return ",".join(filters), subtitle_choice.label

    return ",".join(filters), "不烧录字幕"


def unique_output_path(output_dir: Path, source_file: Path) -> Path:
    base_name = f"{source_file.stem} [PSV]"
    candidate = output_dir / f"{base_name}.mp4"
    index = 1
    while candidate.exists():
        candidate = output_dir / f"{base_name}_{index}.mp4"
        index += 1
    return candidate


def collect_videos(input_dir: Path) -> list[Path]:
    return sorted(
        [
            path
            for path in input_dir.iterdir()
            if path.is_file()
            and path.suffix.lower() in VIDEO_EXTENSIONS
            and not re.search(r"(?:_psv(?:_\d+)?|\s\[PSV\](?:_\d+)?)$", path.stem, re.IGNORECASE)
        ],
        key=extract_episode_sort_key,
    )


def get_source_video_bitrate_kbps(probe_data: dict[str, Any]) -> int | None:
    """从 ffprobe 数据中提取视频流码率（kbps），用于限制输出 maxrate 防止越压越大。"""
    for stream in probe_data.get("streams", []):
        if stream.get("codec_type") == "video":
            br = stream.get("bit_rate")
            if br:
                try:
                    return int(br) // 1000
                except (ValueError, TypeError):
                    pass
    # 回退到 format 总码率（包含音频，但比没有好）
    fmt = probe_data.get("format", {})
    br = fmt.get("bit_rate")
    if br:
        try:
            return int(br) // 1000
        except (ValueError, TypeError):
            pass
    return None


def cap_maxrate(preset_maxrate: str, source_video_kbps: int | None) -> tuple[str, str]:
    """返回 (有效maxrate字符串, 有效bufsize字符串)。
    若源码率已知，则将 maxrate 限制在 min(preset, source×1.5)，防止 H.264 输出大于源文件。
    系数 1.5 为 HEVC→H.264 的编码效率补偿（H.264 需约 1.5-2× HEVC 码率维持同等质量）。
    """
    preset_kbps = int(preset_maxrate.rstrip("kK"))
    if source_video_kbps is None:
        return preset_maxrate, f"{preset_kbps * 2}k"
    # 最低 300k 保证基本画质
    effective_kbps = max(300, min(preset_kbps, int(source_video_kbps * 1.5)))
    return f"{effective_kbps}k", f"{effective_kbps * 2}k"


def build_video_encoder_args(encoder_key: str, preset: QualityPreset, source_video_kbps: int | None = None) -> list[str]:
    maxrate, bufsize = cap_maxrate(preset.maxrate, source_video_kbps)

    if encoder_key == "h264_nvenc":
        return [
            "-c:v",
            "h264_nvenc",
            "-preset",
            preset.nvenc_preset,
            "-rc:v",
            "vbr_hq",
            "-cq:v",
            str(preset.nvenc_cq),
            "-b:v",
            "0",
            "-maxrate:v",
            maxrate,
            "-bufsize:v",
            bufsize,
            "-profile:v",
            "high",
            "-pix_fmt",
            "yuv420p",
        ]

    if encoder_key == "h264_amf":
        # AMF 使用 CQP 模式，不依赖 maxrate，保持原样
        return [
            "-c:v",
            "h264_amf",
            "-usage",
            "transcoding",
            "-quality",
            preset.amf_quality,
            "-rc",
            "cqp",
            "-qp_i",
            str(preset.amf_qp_i),
            "-qp_p",
            str(preset.amf_qp_p),
            "-qp_b",
            str(preset.amf_qp_b),
            "-profile:v",
            "high",
            "-pix_fmt",
            "yuv420p",
        ]

    if encoder_key == "h264_qsv":
        return [
            "-c:v",
            "h264_qsv",
            "-preset",
            preset.qsv_preset,
            "-global_quality",
            str(preset.qsv_global_quality),
            "-look_ahead",
            "0",
            "-profile:v",
            "high",
            "-pix_fmt",
            "nv12",
            "-maxrate",
            maxrate,
            "-bufsize",
            bufsize,
        ]

    return [
        "-c:v",
        "libx264",
        "-preset",
        preset.x264_preset,
        "-profile:v",
        "high",
        "-level",
        "3.1",
        "-crf",
        str(preset.crf),
        "-maxrate",
        maxrate,
        "-bufsize",
        bufsize,
        "-pix_fmt",
        "yuv420p",
    ]


def run_ffmpeg(
    ffmpeg_bin: str,
    input_file: Path,
    output_file: Path,
    filters: str,
    preset: QualityPreset,
    audio_stream: StreamInfo | None,
    encoder_key: str,
    source_video_kbps: int | None = None,
    audio_enhance: str | None = None,
) -> tuple[int, str]:
    base_command = [
        ffmpeg_bin,
        "-hide_banner",
        "-y",
        "-i",
        str(input_file),
        "-map",
        "0:v:0",
    ]

    if audio_stream is not None:
        base_command.extend(["-map", f"0:{audio_stream.absolute_index}?"])
    else:
        base_command.append("-an")

    base_command.extend(["-vf", filters])

    encoder_attempts = [encoder_key]
    if encoder_key != "libx264":
        encoder_attempts.append("libx264")

    last_code = 1
    last_encoder = encoder_key
    for attempt_index, current_encoder in enumerate(encoder_attempts, start=1):
        command = base_command + build_video_encoder_args(current_encoder, preset, source_video_kbps)
        if audio_stream is not None:
            if audio_enhance == "loudnorm":
                audio_filter = "loudnorm=I=-16:TP=-1.5:LRA=11"
            elif audio_enhance is not None:
                audio_filter = f"volume={audio_enhance}dB"
            else:
                audio_filter = None
            if audio_filter:
                command.extend(["-af", audio_filter])
                command.extend(["-c:a", "aac", "-ac", "2", "-b:a", preset.audio_bitrate])
            else:
                command.extend(["-c:a", "copy"])
        command.extend(["-movflags", "+faststart", "-sn", str(output_file)])

        if attempt_index > 1:
            print(f"编码器 {ENCODER_LABELS[last_encoder]} 失败，回退到 {ENCODER_LABELS[current_encoder]} 重试。")

        last_code = subprocess.run(command).returncode
        last_encoder = current_encoder
        if last_code == 0:
            return 0, current_encoder

    return last_code, last_encoder


def ensure_tools() -> tuple[str, str] | None:
    ffmpeg_bin = find_tool("ffmpeg")
    ffprobe_bin = find_tool("ffprobe")
    if ffmpeg_bin and ffprobe_bin:
        return ffmpeg_bin, ffprobe_bin

    print("未找到 ffmpeg 或 ffprobe。")
    print("请把它们加入 PATH，或把 ffmpeg.exe / ffprobe.exe 放在脚本同目录。")
    return None


def build_output_path(
    output_dir: Path,
    source_file: Path,
    series_title: str | None,
    episode_index: int,
    digits: int,
) -> Path:
    if not series_title:
        return unique_output_path(output_dir, source_file)

    base_name = f"{series_title} [PSV] {episode_index:0{digits}d}"
    candidate = output_dir / f"{base_name}.mp4"
    suffix_index = 1
    while candidate.exists():
        candidate = output_dir / f"{base_name}_{suffix_index}.mp4"
        suffix_index += 1
    return candidate


def collect_audio_files(input_dir: Path, output_dir: Path) -> list[Path]:
    resolved_input = input_dir.resolve()
    resolved_output = output_dir.resolve()
    files: list[Path] = []
    for path in resolved_input.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in AUDIO_EXTENSIONS:
            continue
        if re.search(r"\s\[PSV\](?:_\d+)?$", path.stem, re.IGNORECASE):
            continue
        if path.is_relative_to(resolved_output):
            continue
        files.append(path)

    return sorted(
        files,
        key=lambda path: (
            natural_key(str(path.parent.relative_to(resolved_input))),
            natural_key(path.stem),
            path.name.casefold(),
        ),
    )


def build_music_output_path(
    output_dir: Path,
    input_dir: Path,
    source_file: Path,
    overwrite: bool,
    used_paths: set[Path],
) -> Path | None:
    try:
        relative_parent = source_file.parent.resolve().relative_to(input_dir.resolve())
    except ValueError:
        relative_parent = Path(".")

    target_dir = output_dir / relative_parent
    target_dir.mkdir(parents=True, exist_ok=True)

    base_name = f"{source_file.stem} [PSV]"
    candidate = target_dir / f"{base_name}.mp3"
    if not overwrite and candidate.exists():
        return None

    index = 1
    while candidate in used_paths:
        candidate = target_dir / f"{base_name}_{index}.mp3"
        index += 1

    used_paths.add(candidate)
    return candidate


def find_embedded_cover_index(probe_data: dict[str, Any]) -> int | None:
    for stream in probe_data.get("streams", []):
        if stream.get("codec_type") != "video":
            continue
        if stream.get("disposition", {}).get("attached_pic"):
            return int(stream.get("index", 0))
    return None


def find_external_cover(source_file: Path) -> Path | None:
    directory = source_file.parent
    if not directory.is_dir():
        return None
    by_name = {entry.name.casefold(): entry for entry in directory.iterdir() if entry.is_file()}
    for cover_name in COVER_FILENAMES:
        candidate = by_name.get(cover_name)
        if candidate:
            return candidate
    return None


def run_ffmpeg_audio(
    ffmpeg_bin: str,
    input_file: Path,
    output_file: Path,
    bitrate: str,
    probe_data: dict[str, Any],
    cover_mode: str,
    tags: dict[str, str],
) -> tuple[int, str | None]:
    command = [ffmpeg_bin, "-hide_banner", "-y", "-i", str(input_file)]

    cover_kind: str | None = None
    if cover_mode != "none":
        embedded_index = find_embedded_cover_index(probe_data)
        external_cover = None if embedded_index is not None else find_external_cover(input_file)
        if embedded_index is not None:
            cover_kind = "embedded"
            command.extend(["-map", "0:a:0", "-map", f"0:{embedded_index}"])
            if cover_mode == "normalize":
                command.extend(["-c:v", "mjpeg", "-vf", COVER_SCALE_FILTER, "-q:v", "3"])
            else:
                command.extend(["-c:v", "copy"])
            command.extend(["-disposition:v:0", "attached_pic"])
        elif external_cover is not None:
            cover_kind = "external"
            command.extend(["-i", str(external_cover), "-map", "0:a:0", "-map", "1:v:0"])
            if cover_mode == "normalize":
                command.extend(["-c:v", "mjpeg", "-vf", COVER_SCALE_FILTER, "-q:v", "3"])
            else:
                command.extend(["-c:v", "copy"])
            command.extend(["-disposition:v:0", "attached_pic"])

    if cover_kind is None:
        command.append("-vn")

    command.extend(["-map_metadata", "-1"])
    for key, value in tags.items():
        command.extend(["-metadata", f"{key}={value}"])

    command.extend(
        [
            "-c:a",
            "libmp3lame",
            "-b:a",
            bitrate,
            "-id3v2_version",
            "3",
            str(output_file),
        ]
    )

    return subprocess.run(command).returncode, cover_kind


def ask_music_settings() -> MusicSettings:
    print()
    print("MP3 码率（体积按 4-5 分钟歌曲估算）：")
    for key, (_, label) in MUSIC_PRESETS.items():
        print(f"{key}. {label}")
    bitrate_choice = ask_choice(f"请选择 [1-{len(MUSIC_PRESETS)}，默认 1]：", MUSIC_PRESETS, "1")
    bitrate, bitrate_label = MUSIC_PRESETS[bitrate_choice]

    print()
    print("封面处理：")
    print("1. 自动内嵌并规范为 ≤800px 的 Baseline JPEG（推荐，PSV 兼容性最好）")
    print("2. 原样内嵌，不缩放")
    print("3. 不内嵌封面")
    cover_choice = ask_choice("请选择 [1/2/3，默认 1]：", MUSIC_COVER_MODES, "1")

    print()
    overwrite = ask_choice(
        "输出文件已存在时：[1=跳过，2=覆盖，默认 1]：",
        {"1": False, "2": True},
        "1",
    ) == "2"

    return MusicSettings(
        bitrate=bitrate,
        bitrate_label=bitrate_label,
        cover_mode=MUSIC_COVER_MODES[cover_choice],
        overwrite=overwrite,
    )


def run_music_mode(ffmpeg_bin: str, ffprobe_bin: str) -> int:
    input_dir = choose_input_directory("选择要转换的音乐目录")
    if not input_dir:
        print("未选择输入目录，程序结束。")
        input("按回车退出...")
        return 1
    input_dir = input_dir.resolve()

    print()
    print("接下来选择输出目录。")
    print("如果取消选择，将在输入目录下自动创建 `psv_music` 文件夹。")
    selected = choose_directory_dialog("选择输出目录（取消则使用默认）", must_exist=False)
    output_dir = selected.resolve() if selected else (input_dir / "psv_music")
    if output_dir == input_dir or output_dir in input_dir.parents:
        print("输出目录不能是输入目录本身或它的上级，已改用默认目录 psv_music。")
        output_dir = input_dir / "psv_music"
    output_dir.mkdir(parents=True, exist_ok=True)

    audio_files = collect_audio_files(input_dir, output_dir)
    if not audio_files:
        print(f"目录中没有找到可转换的音频：{input_dir}")
        input("按回车退出...")
        return 1

    settings = ask_music_settings()

    print()
    print("准备开始：")
    print(f"输入目录：{input_dir}")
    print(f"输出目录：{output_dir}")
    print(f"文件数量：{len(audio_files)}")
    print(f"输出格式：MP3 {settings.bitrate_label}")
    print(f"封面处理：{MUSIC_COVER_MODE_LABELS[settings.cover_mode]}")
    print(f"已存在文件：{'覆盖' if settings.overwrite else '跳过'}")
    print()

    success_count = 0
    skipped_count = 0
    failed_files: list[str] = []
    used_paths: set[Path] = set()

    for index, audio_file in enumerate(audio_files, start=1):
        print("-" * 68)
        print(f"[{index}/{len(audio_files)}] 正在处理：{audio_file.name}")

        output_file = build_music_output_path(
            output_dir, input_dir, audio_file, settings.overwrite, used_paths
        )
        if output_file is None:
            skipped_count += 1
            print("输出文件已存在，跳过。")
            continue

        probe_data = ffprobe_json(ffprobe_bin, audio_file)
        clean_tags = probe_clean_tags(ffprobe_bin, audio_file)
        return_code, cover_kind = run_ffmpeg_audio(
            ffmpeg_bin,
            audio_file,
            output_file,
            settings.bitrate,
            probe_data,
            settings.cover_mode,
            clean_tags,
        )

        if return_code == 0:
            success_count += 1
            input_mb = audio_file.stat().st_size / 1024 / 1024
            output_mb = output_file.stat().st_size / 1024 / 1024
            print(f"封面：{MUSIC_COVER_KIND_LABELS.get(cover_kind, '无')}")
            print(f"文件大小：{input_mb:.1f} MB → {output_mb:.1f} MB")
            print(f"完成：{output_file.relative_to(output_dir)}")
        else:
            failed_files.append(audio_file.name)
            print(f"失败：{audio_file.name}")

    print()
    print("=" * 68)
    summary = f"处理完成，成功 {success_count} / {len(audio_files)}"
    if skipped_count:
        summary += f"，跳过 {skipped_count}"
    print(summary)
    print(f"输出目录：{output_dir}")
    if failed_files:
        print("失败文件：")
        for name in failed_files:
            print(f" - {name}")
    print("=" * 68)
    input("按回车退出...")
    return 0 if not failed_files else 2


def run_video_mode(ffmpeg_bin: str, ffprobe_bin: str) -> int:
    input_dir = choose_input_directory()
    if not input_dir:
        print("未选择输入目录，程序结束。")
        input("按回车退出...")
        return 1

    videos = collect_videos(input_dir)
    if not videos:
        print(f"目录中没有找到可处理的视频：{input_dir}")
        input("按回车退出...")
        return 1

    output_dir = choose_output_directory(input_dir)
    settings = ask_settings(ffmpeg_bin)
    width, height, resolution_label = settings.resolution
    probe_cache = {video_file: ffprobe_json(ffprobe_bin, video_file) for video_file in videos}
    external_subtitle_cache = build_external_subtitle_cache(videos)
    series_subtitle_key: str | None = None
    if settings.series_title:
        series_subtitle_key = choose_series_subtitle(videos, probe_cache, external_subtitle_cache)

    print()
    print("准备开始：")
    print(f"输入目录：{input_dir}")
    print(f"输出目录：{output_dir}")
    print(f"文件数量：{len(videos)}")
    print(f"画面模式：{'智能铺满（超宽画幅自动保留比例）' if settings.frame_mode == 'crop' else '保留全画面'}")
    print(f"输出分辨率：{resolution_label}")
    print(f"压缩档位：{settings.preset.label}")
    print(f"字幕底边距：{settings.subtitle_margin}px")
    print(f"外挂 ASS/SSA：{EXTERNAL_ASS_MODE_LABELS[settings.external_ass_mode]}")
    print(f"编码器：{settings.encoder_label}")
    if settings.audio_enhance == "loudnorm":
        audio_enhance_label = "响度归一化（loudnorm EBU R128）"
    elif settings.audio_enhance is not None:
        audio_enhance_label = f"固定提升 +{settings.audio_enhance} dB"
    else:
        audio_enhance_label = "不处理"
    print(f"音频处理：{audio_enhance_label}")
    print(f"命名方式：{settings.series_title + ' [PSV] 文件名识别集数' if settings.series_title else '保留原文件名并追加 [PSV]'}")
    if settings.series_title:
        print(f"剧集字幕：{'不烧录字幕' if not series_subtitle_key else '按全局所选字幕自动匹配'}")
    print()

    success_count = 0
    failed_files: list[str] = []
    detected_episode_numbers = [episode for episode in (extract_episode_number(video_file) for video_file in videos) if episode is not None]
    episode_digits = max(2, len(str(max(detected_episode_numbers, default=len(videos)))))

    for index, video_file in enumerate(videos, start=1):
        print("-" * 68)
        print(f"[{index}/{len(videos)}] 正在处理：{video_file.name}")

        probe_data = probe_cache.get(video_file, {})
        episode_number = extract_episode_number(video_file)
        audio_stream = choose_audio_stream(video_file, get_streams(probe_data, "audio"))
        if settings.series_title:
            subtitle_choice = resolve_series_subtitle(
                video_file,
                probe_data,
                series_subtitle_key,
                external_subtitles=external_subtitle_cache.get(video_file),
            )
        else:
            subtitle_choice = choose_subtitle(
                video_file,
                probe_data,
                external_subtitles=external_subtitle_cache.get(video_file),
            )
        filters, subtitle_message = build_filter_chain(
            video_file,
            probe_data,
            settings.frame_mode,
            width,
            height,
            subtitle_choice,
            settings.subtitle_margin,
            settings.external_ass_mode,
        )
        output_file = build_output_path(
            output_dir,
            video_file,
            settings.series_title,
            episode_number or index,
            episode_digits,
        )

        if audio_stream is None:
            print("音轨处理：不输出音频")
        else:
            print(f"音轨处理：{build_stream_label(audio_stream)}")
        print(f"字幕处理：{subtitle_message}")
        if settings.series_title:
            print(f"集数识别：{episode_number if episode_number is not None else f'未识别，回退到顺序 {index}'}")
        print(f"输出文件：{output_file.name}")

        source_video_kbps = get_source_video_bitrate_kbps(probe_data)
        return_code, used_encoder = run_ffmpeg(
            ffmpeg_bin,
            video_file,
            output_file,
            filters,
            settings.preset,
            audio_stream,
            settings.encoder_key,
            source_video_kbps=source_video_kbps,
            audio_enhance=settings.audio_enhance,
        )
        if return_code == 0:
            success_count += 1
            print(f"视频编码：{ENCODER_LABELS[used_encoder]}")
            input_mb = video_file.stat().st_size / 1024 / 1024
            output_mb = output_file.stat().st_size / 1024 / 1024
            size_ratio = output_mb / input_mb if input_mb > 0 else 1.0
            print(f"文件大小：{input_mb:.1f} MB → {output_mb:.1f} MB（{size_ratio:.0%}）")
            if output_file.stat().st_size > video_file.stat().st_size:
                print("警告：输出文件大于源文件，源文件可能已是高效编码（如 HEVC/AV1），建议切换到更低质量档位")
            print(f"完成：{output_file.name}")
        else:
            failed_files.append(video_file.name)
            print(f"失败：{video_file.name}")

    print()
    print("=" * 68)
    print(f"处理完成，成功 {success_count} / {len(videos)}")
    print(f"输出目录：{output_dir}")
    if failed_files:
        print("失败文件：")
        for name in failed_files:
            print(f" - {name}")
    print("=" * 68)
    input("按回车退出...")
    return 0 if not failed_files else 2


def main() -> int:
    print_header()

    tools = ensure_tools()
    if not tools:
        input("按回车退出...")
        return 1
    ffmpeg_bin, ffprobe_bin = tools

    print()
    print("功能选择：")
    print("1. 视频压缩（转为 PSV 兼容 MP4）")
    print("2. 音乐转换（转为 PSV 兼容 MP3，含内嵌封面）")
    mode_choice = ask_choice("请选择 [1/2，默认 1]：", {"1": "video", "2": "music"}, "1")
    if mode_choice == "2":
        return run_music_mode(ffmpeg_bin, ffprobe_bin)
    return run_video_mode(ffmpeg_bin, ffprobe_bin)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\n已取消。")
        raise SystemExit(130)
