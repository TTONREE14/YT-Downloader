#!/usr/bin/env python3
"""
YT-Downloader — Download videos from any YouTube channel or playlist.
Select individual videos, grab the top 20 most popular from a channel,
or download an entire playlist. Supports MP4 and MP3 with quality selection.
"""

import os
import sys
import re
import json
import subprocess
import shutil
from pathlib import Path

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich import box
from InquirerPy import inquirer
from InquirerPy.separator import Separator

console = Console()

# ── Defaults ─────────────────────────────────────────────────────────────────

DOWNLOADS_DIR = Path.home() / "Downloads" / "YT-Downloader"

VIDEO_QUALITIES = [
    {"name": "Best available",       "value": "bestvideo+bestaudio/best"},
    {"name": "1080p (Full HD)",      "value": "bestvideo[height<=1080]+bestaudio/best[height<=1080]"},
    {"name": "720p  (HD)",           "value": "bestvideo[height<=720]+bestaudio/best[height<=720]"},
    {"name": "480p  (SD)",           "value": "bestvideo[height<=480]+bestaudio/best[height<=480]"},
    {"name": "360p  (Low)",          "value": "bestvideo[height<=360]+bestaudio/best[height<=360]"},
]

AUDIO_QUALITIES = [
    {"name": "Best (320 kbps)",  "value": "320"},
    {"name": "High (256 kbps)",  "value": "256"},
    {"name": "Medium (192 kbps)","value": "192"},
    {"name": "Standard (128 kbps)","value": "128"},
    {"name": "Low (96 kbps)",    "value": "96"},
]


# ── Helpers ──────────────────────────────────────────────────────────────────

def check_dependencies():
    """Make sure yt-dlp is importable and ffmpeg is available."""
    try:
        import yt_dlp  # noqa: F401
    except ImportError:
        console.print("[red]yt-dlp is not installed.[/] Run: pip install yt-dlp")
        sys.exit(1)

    if not shutil.which("ffmpeg"):
        if sys.platform == "win32":
            hint = "Download it from: [cyan]https://ffmpeg.org/download.html[/]"
        else:
            hint = "Install it with: [cyan]sudo apt install ffmpeg[/]"
        console.print(
            "[yellow]Warning:[/] ffmpeg not found. "
            "MP3 conversion and high-quality MP4 merging require ffmpeg.\n"
            f"{hint}"
        )


def detect_url_type(raw: str) -> str:
    """Detect whether the URL is a single video, playlist, or channel."""
    raw = raw.strip()
    # Playlist URLs (but not a video URL that happens to have a list param)
    if "/playlist" in raw:
        return "playlist"
    # Single video URLs: watch?v=, youtu.be/, /shorts/
    if any(p in raw for p in ("watch?v=", "youtu.be/", "/shorts/")):
        # A video link with list= is treated as playlist by default
        if "list=" in raw:
            return "video_or_playlist"
        return "video"
    if "list=" in raw:
        return "playlist"
    return "channel"


def normalise_url(raw: str) -> str:
    """Accept various channel/playlist URL formats and return a usable URL."""
    raw = raw.strip().rstrip("/")
    # Already a full URL
    if raw.startswith("http"):
        return raw
    # Handle @handle without URL
    if raw.startswith("@"):
        return f"https://www.youtube.com/{raw}"
    return raw


def fetch_channel_videos(channel_url: str) -> list[dict]:
    """
    Use yt-dlp to get a list of videos from the channel.
    Returns a list of dicts with keys: id, title, view_count, duration, url, upload_date.
    """
    import yt_dlp

    videos = []

    # Ensure URL points to the videos tab
    url = channel_url
    if "/videos" not in url:
        url = url.rstrip("/") + "/videos"

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": True,          # don't download, just list
        "skip_download": True,
        "playlistend": 200,            # fetch up to 200 for sorting
        "ignoreerrors": True,
    }

    with console.status("[bold cyan]Fetching channel videos… this may take a moment", spinner="dots"):
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            try:
                info = ydl.extract_info(url, download=False)
            except Exception as e:
                console.print(f"[red]Error fetching channel:[/] {e}")
                sys.exit(1)

    if not info:
        console.print("[red]Could not retrieve channel information.[/]")
        sys.exit(1)

    entries = info.get("entries", [])
    if not entries:
        console.print("[red]No videos found on this channel.[/]")
        sys.exit(1)

    channel_title = info.get("channel", info.get("uploader", "Unknown Channel"))

    for entry in entries:
        if entry is None:
            continue
        videos.append({
            "id": entry.get("id", ""),
            "title": entry.get("title", "Unknown"),
            "view_count": entry.get("view_count", 0) or 0,
            "duration": entry.get("duration") or 0,
            "url": f"https://www.youtube.com/watch?v={entry.get('id', '')}",
            "upload_date": entry.get("upload_date", ""),
        })

    return channel_title, videos


def fetch_playlist_videos(playlist_url: str) -> tuple[str, list[dict]]:
    """
    Use yt-dlp to get a list of videos from a YouTube playlist.
    Returns (playlist_title, list of video dicts).
    """
    import yt_dlp

    videos = []

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": True,
        "skip_download": True,
        "ignoreerrors": True,
    }

    with console.status("[bold cyan]Fetching playlist videos… this may take a moment", spinner="dots"):
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            try:
                info = ydl.extract_info(playlist_url, download=False)
            except Exception as e:
                console.print(f"[red]Error fetching playlist:[/] {e}")
                sys.exit(1)

    if not info:
        console.print("[red]Could not retrieve playlist information.[/]")
        sys.exit(1)

    entries = info.get("entries", [])
    if not entries:
        console.print("[red]No videos found in this playlist.[/]")
        sys.exit(1)

    playlist_title = info.get("title", "Unknown Playlist")

    for entry in entries:
        if entry is None:
            continue
        videos.append({
            "id": entry.get("id", ""),
            "title": entry.get("title", "Unknown"),
            "view_count": entry.get("view_count", 0) or 0,
            "duration": entry.get("duration") or 0,
            "url": f"https://www.youtube.com/watch?v={entry.get('id', '')}",
            "upload_date": entry.get("upload_date", ""),
        })

    return playlist_title, videos


def format_duration(seconds: int) -> str:
    if not seconds:
        return "??:??"
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def format_views(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(n)


def display_video_table(videos: list[dict], title: str = "Channel Videos"):
    """Print a numbered table of videos."""
    table = Table(title=title, box=box.ROUNDED, show_lines=False)
    table.add_column("#", style="dim", width=4, justify="right")
    table.add_column("Title", style="bold white", max_width=65)
    table.add_column("Views", style="green", justify="right", width=10)
    table.add_column("Duration", style="cyan", justify="right", width=10)

    for i, v in enumerate(videos, 1):
        table.add_row(
            str(i),
            v["title"][:65],
            format_views(v["view_count"]),
            format_duration(v["duration"]),
        )

    console.print(table)


def select_videos(videos: list[dict]) -> list[dict]:
    """Interactive video selection with checkboxes."""
    choices = []
    for i, v in enumerate(videos, 1):
        label = f"{i:>3}. {v['title'][:60]:<60}  {format_views(v['view_count']):>7} views  {format_duration(v['duration'])}"
        choices.append({"name": label, "value": i - 1})

    selected_indices = inquirer.checkbox(
        message="Select videos to download (Space to select, Enter to confirm):",
        choices=choices,
        cycle=True,
        instruction="(↑↓ navigate, Space select, Enter confirm)",
    ).execute()

    if not selected_indices:
        console.print("[yellow]No videos selected.[/]")
        return []

    return [videos[i] for i in selected_indices]


def choose_format() -> str:
    """Let user choose MP4 or MP3."""
    fmt = inquirer.select(
        message="Download format:",
        choices=[
            {"name": "🎬  MP4 (Video)", "value": "mp4"},
            {"name": "🎵  MP3 (Audio only)", "value": "mp3"},
        ],
    ).execute()
    return fmt


def choose_video_quality() -> str:
    choices = [{"name": q["name"], "value": q["value"]} for q in VIDEO_QUALITIES]
    return inquirer.select(message="Video quality:", choices=choices).execute()


def choose_audio_quality() -> str:
    choices = [{"name": q["name"], "value": q["value"]} for q in AUDIO_QUALITIES]
    return inquirer.select(message="Audio quality (bitrate):", choices=choices).execute()


def choose_download_dir() -> Path:
    """Ask user for download directory or use default."""
    use_default = inquirer.confirm(
        message=f"Save to {DOWNLOADS_DIR}?",
        default=True,
    ).execute()

    if use_default:
        path = DOWNLOADS_DIR
    else:
        custom = inquirer.text(
            message="Enter download directory:",
            default=str(DOWNLOADS_DIR),
        ).execute()
        path = Path(custom).expanduser()

    path.mkdir(parents=True, exist_ok=True)
    return path


def download_videos(videos: list[dict], fmt: str, quality: str, output_dir: Path):
    """Download selected videos with yt-dlp."""
    import yt_dlp

    total = len(videos)
    console.print(f"\n[bold green]Downloading {total} video(s) to:[/] {output_dir}\n")

    for idx, video in enumerate(videos, 1):
        console.rule(f"[cyan][{idx}/{total}][/] {video['title'][:70]}")

        if fmt == "mp3":
            ydl_opts = {
                "format": "bestaudio/best",
                "postprocessors": [{
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": quality,
                }],
                "outtmpl": str(output_dir / "%(title)s.%(ext)s"),
                "ignoreerrors": True,
                "no_warnings": False,
                "quiet": False,
                "noprogress": False,
            }
        else:
            ydl_opts = {
                "format": quality,
                "merge_output_format": "mp4",
                "outtmpl": str(output_dir / "%(title)s.%(ext)s"),
                "ignoreerrors": True,
                "no_warnings": False,
                "quiet": False,
                "noprogress": False,
                "postprocessors": [{
                    "key": "FFmpegVideoConvertor",
                    "preferedformat": "mp4",
                }],
            }

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            try:
                ydl.download([video["url"]])
                console.print(f"  [green]✓ Done[/]")
            except Exception as e:
                console.print(f"  [red]✗ Failed: {e}[/]")

    console.print(f"\n[bold green]All downloads complete![/]  Saved to: {output_dir}\n")


# ── Main ─────────────────────────────────────────────────────────────────────

def pick_format_quality_dir_and_download(selected: list[dict]):
    """Shared flow: choose format, quality, directory, then download."""
    console.print(f"\n[bold]{len(selected)}[/] video(s) selected.\n")

    fmt = choose_format()

    if fmt == "mp4":
        quality = choose_video_quality()
    else:
        quality = choose_audio_quality()

    output_dir = choose_download_dir()
    download_videos(selected, fmt, quality, output_dir)


def channel_flow(channel_url: str):
    """Handle channel URL: fetch videos, offer top-20 or manual pick."""
    channel_title, videos = fetch_channel_videos(channel_url)
    console.print(f"[bold]Channel:[/] {channel_title}  —  [bold]{len(videos)}[/] videos found\n")

    mode = inquirer.select(
        message="What would you like to download?",
        choices=[
            {"name": "🔥  Top 20 most popular videos", "value": "top20"},
            {"name": "📋  Select videos manually from list", "value": "select"},
        ],
    ).execute()

    if mode == "top20":
        sorted_vids = sorted(videos, key=lambda v: v["view_count"], reverse=True)[:20]
        display_video_table(sorted_vids, title=f"Top 20 Most Popular — {channel_title}")

        confirm = inquirer.confirm(message="Download these 20 videos?", default=True).execute()
        if not confirm:
            console.print("[yellow]Cancelled.[/]")
            return
        selected = sorted_vids
    else:
        display_video_table(videos, title=f"All Videos — {channel_title}")
        selected = select_videos(videos)
        if not selected:
            return

    pick_format_quality_dir_and_download(selected)


def video_flow(video_url: str):
    """Handle a single video URL: fetch metadata, then download."""
    import yt_dlp

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "ignoreerrors": True,
    }

    with console.status("[bold cyan]Fetching video info…", spinner="dots"):
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            try:
                info = ydl.extract_info(video_url, download=False)
            except Exception as e:
                console.print(f"[red]Error fetching video:[/] {e}")
                sys.exit(1)

    if not info:
        console.print("[red]Could not retrieve video information.[/]")
        sys.exit(1)

    video = {
        "id": info.get("id", ""),
        "title": info.get("title", "Unknown"),
        "view_count": info.get("view_count", 0) or 0,
        "duration": info.get("duration") or 0,
        "url": video_url,
        "upload_date": info.get("upload_date", ""),
    }

    display_video_table([video], title="Video")
    confirm = inquirer.confirm(message="Download this video?", default=True).execute()
    if not confirm:
        console.print("[yellow]Cancelled.[/]")
        return

    pick_format_quality_dir_and_download([video])


def playlist_flow(playlist_url: str):
    """Handle playlist URL: fetch videos, offer download-all or manual pick."""
    playlist_title, videos = fetch_playlist_videos(playlist_url)
    console.print(f"[bold]Playlist:[/] {playlist_title}  —  [bold]{len(videos)}[/] videos found\n")

    mode = inquirer.select(
        message="What would you like to download?",
        choices=[
            {"name": "📥  Download entire playlist", "value": "all"},
            {"name": "📋  Select videos manually from list", "value": "select"},
        ],
    ).execute()

    if mode == "all":
        display_video_table(videos, title=f"Playlist — {playlist_title}")
        confirm = inquirer.confirm(
            message=f"Download all {len(videos)} videos?", default=True
        ).execute()
        if not confirm:
            console.print("[yellow]Cancelled.[/]")
            return
        selected = videos
    else:
        display_video_table(videos, title=f"Playlist — {playlist_title}")
        selected = select_videos(videos)
        if not selected:
            return

    pick_format_quality_dir_and_download(selected)


def main():
    console.print(
        Panel.fit(
            "[bold cyan]YT-Downloader[/]\n"
            "[dim]Download from any YouTube channel, playlist, or video[/]\n"
            "[dim]Supports MP4 / MP3 with quality selection[/]",
            border_style="cyan",
        )
    )

    check_dependencies()

    # 1. Get URL
    raw_url = inquirer.text(
        message="Enter YouTube URL (channel, playlist, or video):",
        long_instruction="Examples: https://www.youtube.com/@channel  |  https://www.youtube.com/playlist?list=PLxxx  |  https://youtu.be/xxxxx",
        validate=lambda val: len(val.strip()) > 0 or "Please enter a URL",
    ).execute()

    url = normalise_url(raw_url)
    url_type = detect_url_type(url)

    # If a video link also contains a playlist, ask the user what they want
    if url_type == "video_or_playlist":
        intent = inquirer.select(
            message="This URL points to a video inside a playlist. What do you want?",
            choices=[
                {"name": "🎬  Download just this single video", "value": "video"},
                {"name": "📋  Download from the full playlist", "value": "playlist"},
            ],
        ).execute()
        url_type = intent

    if url_type == "video":
        console.print(f"[dim]Video URL:[/] {url}\n")
        video_flow(url)
    elif url_type == "playlist":
        console.print(f"[dim]Playlist URL:[/] {url}\n")
        playlist_flow(url)
    else:
        console.print(f"[dim]Channel URL:[/] {url}\n")
        channel_flow(url)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        console.print("\n[yellow]Interrupted. Goodbye![/]")
        sys.exit(0)
