"""Podcast-to-Video Storyboard, AI Cover Art SVG, Animated Captions (SRT/VTT), and Content Repurposing."""

import html
from pathlib import Path
import re
import subprocess
from typing import Any, Dict, List, Optional

from app.core.config import get_settings
from app.services.audio_production import _resolve_ffmpeg

settings = get_settings()


def _fmt_srt_time(seconds: float) -> str:
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    ms = int((seconds - int(seconds)) * 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def generate_srt_captions(segments: List[Dict[str, Any]]) -> str:
    lines: List[str] = []
    for idx, seg in enumerate(segments, start=1):
        start = _fmt_srt_time(float(seg.get("start_sec", 0.0)))
        end = _fmt_srt_time(float(seg.get("end_sec", 5.0)))
        lines.append(f"{idx}\n{start} --> {end}\n[{seg['speaker_name']}] {seg['text']}\n")
    return "\n".join(lines)


def generate_cover_art_svg(
    episode_id: int,
    title: str,
    topic: str,
    host_a_name: str,
    host_b_name: str,
) -> str:
    """Create a studio-quality SVG cover art & thumbnail file for the episode."""
    out_dir = settings.media_path / f"episode_{episode_id}"
    out_dir.mkdir(parents=True, exist_ok=True)
    svg_path = out_dir / f"cover_{episode_id}.svg"

    safe_title = html.escape(title[:72])
    safe_topic = html.escape(topic[:55] or "Autonomous Knowledge Intelligence")
    safe_hosts = html.escape(f"{host_a_name}  x  {host_b_name}")

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="1200" viewBox="0 0 1200 1200">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#0f172a"/>
      <stop offset="50%" stop-color="#1e1b4b"/>
      <stop offset="100%" stop-color="#083344"/>
    </linearGradient>
    <linearGradient id="accent" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#6366f1"/>
      <stop offset="100%" stop-color="#06b6d4"/>
    </linearGradient>
  </defs>
  <rect width="1200" height="1200" fill="url(#bg)" rx="48"/>
  <circle cx="960" cy="240" r="220" fill="#6366f1" opacity="0.16"/>
  <circle cx="220" cy="960" r="260" fill="#06b6d4" opacity="0.14"/>
  <rect x="88" y="92" width="220" height="52" rx="26" fill="url(#accent)"/>
  <text x="198" y="126" font-family="Inter, Arial, sans-serif" font-size="24" font-weight="700" fill="#ffffff" text-anchor="middle">AUDIBLE</text>
  <text x="88" y="250" font-family="Inter, Arial, sans-serif" font-size="30" font-weight="600" fill="#38bdf8">{safe_topic}</text>
  <foreignObject x="88" y="300" width="1024" height="440">
    <div xmlns="http://www.w3.org/1999/xhtml" style="font-family: Inter, Arial, sans-serif; font-size: 64px; font-weight: 800; line-height: 1.15; color: #f8fafc;">
      {safe_title}
    </div>
  </foreignObject>
  <g transform="translate(88, 820)">
    <rect x="0" y="0" width="1024" height="120" rx="24" fill="#0f172a" fill-opacity="0.72" stroke="#334155" stroke-width="2"/>
    <text x="40" y="54" font-family="Inter, Arial, sans-serif" font-size="24" fill="#94a3b8">EVIDENCE-GROUNDED AI HOSTS</text>
    <text x="40" y="92" font-family="Inter, Arial, sans-serif" font-size="32" font-weight="700" fill="#f1f5f9">{safe_hosts}</text>
  </g>
  <text x="88" y="1090" font-family="Inter, Arial, sans-serif" font-size="24" fill="#94a3b8">VERIFIED CLAIMS  |  TRACEABLE CITATIONS  |  EPISODE #{episode_id}</text>
</svg>"""
    svg_path.write_text(svg, encoding="utf-8")
    return str(svg_path)


def build_video_storyboard(
    episode_id: int,
    title: str,
    segments: List[Dict[str, Any]],
    host_a_cfg: Dict[str, Any],
    host_b_cfg: Dict[str, Any],
) -> Dict[str, Any]:
    """Produce synchronized YouTube 16:9 and Shorts/Reels 9:16 video scenes plus SRT captions."""
    srt_text = generate_srt_captions(segments)
    out_dir = settings.media_path / f"episode_{episode_id}"
    out_dir.mkdir(parents=True, exist_ok=True)
    srt_path = out_dir / f"captions_{episode_id}.srt"
    srt_path.write_text(srt_text, encoding="utf-8")

    scenes = []
    short_clips = []
    for seg in segments:
        dur = round(float(seg.get("end_sec", 5.0)) - float(seg.get("start_sec", 0.0)), 2)
        active_host = host_a_cfg if seg.get("speaker_role") == "host_a" else host_b_cfg
        scenes.append(
            {
                "turn_index": seg["turn_index"],
                "start_sec": seg["start_sec"],
                "end_sec": seg["end_sec"],
                "speaker": seg["speaker_name"],
                "avatar_color": active_host.get("avatar_color", "#6366f1"),
                "emotion": seg.get("emotion", "analytical"),
                "caption": seg["text"],
                "has_citation": bool(seg.get("claim_ids")),
            }
        )
        if seg.get("claim_ids") and len(short_clips) < 3:
            short_clips.append(
                {
                    "clip_title": f"Highlight #{len(short_clips) + 1}: {seg['speaker_name']}",
                    "aspect_ratio": "9:16",
                    "start_sec": seg["start_sec"],
                    "end_sec": seg["end_sec"],
                    "duration_sec": dur,
                    "hook": seg["text"][:140],
                }
            )

    return {
        "youtube_16_9": {"resolution": "1920x1080", "fps": 30, "scene_count": len(scenes)},
        "shorts_9_16": {"resolution": "1080x1920", "clips": short_clips},
        "srt_path": str(srt_path),
        "srt_preview": srt_text[:1500],
        "scenes": scenes,
    }


def _clean_claim_line(text: str) -> str:
    cleaned = re.sub(
        r"^(However|Conversely|On the other hand|Furthermore|Additionally|Meanwhile)\s*,?\s*",
        "",
        (text or "").strip(),
        flags=re.IGNORECASE,
    )
    return (cleaned[0].upper() + cleaned[1:]) if cleaned else ""


def generate_repurposed_content(
    title: str,
    topic: str,
    brief: Dict[str, Any],
    claims: List[Any],
    segments: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Generate full transcript, blog article, newsletter, LinkedIn, Instagram captions, and research notes."""
    transcript_lines = [
        f"[{seg['start_sec']:.1f}s - {seg['end_sec']:.1f}s] {seg['speaker_name']} ({seg['emotion']}): {seg['text']}"
        for seg in segments
    ]
    contrast_re = re.compile(
        r"^(However|Conversely|On the other hand|Critics|Skeptics)|\b(caution|warn|risk|cost|higher|corrode|cannot|rejected)\b",
        re.IGNORECASE,
    )
    ordered_claims = [c for c in claims if not contrast_re.search(c.claim_text)] + [
        c for c in claims if contrast_re.search(c.claim_text)
    ]
    bullet_claims = "\n".join(
        f"- **{_clean_claim_line(c.claim_text)}** _(Confidence: {int(c.confidence * 100)}% | Status: {c.status})_"
        for c in ordered_claims[:6]
    )
    takeaways = "\n".join(f"- {_clean_claim_line(c.claim_text)}" for c in ordered_claims[:4])
    thesis = _clean_claim_line(brief.get("core_thesis", "")) or (_clean_claim_line(ordered_claims[0].claim_text) if ordered_claims else topic)

    blog_article = (
        f"# {title}\n\n"
        f"**Topic:** {topic}\n\n"
        f"## Executive Summary\n{thesis}\n\n"
        f"## Evidence-Verified Findings\n{bullet_claims}\n\n"
        f"## Key Discussion Highlights\n" + "\n\n".join(f"> **{s['speaker_name']}:** {s['text']}" for s in segments[:4])
    )
    newsletter = (
        f"Subject: {title} — Verified Insights\n\n"
        f"Hi reader,\n\nIn today's Audible brief on {topic}, our AI hosts investigated the primary evidence:\n\n"
        f"{takeaways}\n\nOpen the interactive player to click any claim and inspect its original source."
    )
    linkedin_post = (
        f"New deep-dive episode: {title}\n\n"
        f"Key evidence-verified takeaways on {topic}:\n{takeaways}\n\n"
        f"#AgenticAI #KnowledgeIntelligence #Audible"
    )
    instagram_caption = (
        f"{title} — broken down with live source citations!\n"
        f"Swipe through the verified claims and let us know which viewpoint you back.\n"
        f"#AIResearch #Podcast #TechExplained"
    )
    social_thread = [
        f"1/ New Audible episode: {title}",
        *[f"{i + 2}/ {_clean_claim_line(c.claim_text)[:220]} (Confidence: {int(c.confidence * 100)}%)" for i, c in enumerate(ordered_claims[:3])],
    ]

    return {
        "full_transcript": "\n".join(transcript_lines),
        "blog_article": blog_article,
        "newsletter": newsletter,
        "linkedin_post": linkedin_post,
        "instagram_caption": instagram_caption,
        "social_thread": social_thread,
        "research_notes": bullet_claims,
    }


def render_episode_mp4(episode_id: int, audio_wav_path: str, aspect: str = "16:9") -> Optional[str]:
    """Render a real playable H.264 MP4 video using bundled FFmpeg + studio frame + episode audio."""
    ffmpeg_exe = _resolve_ffmpeg()
    if not ffmpeg_exe or not audio_wav_path or not Path(audio_wav_path).exists():
        return None

    out_dir = settings.media_path / f"episode_{episode_id}"
    out_dir.mkdir(parents=True, exist_ok=True)
    suffix = "shorts" if aspect == "9:16" else "youtube"
    mp4_path = out_dir / f"episode_{episode_id}_{suffix}.mp4"
    ppm_path = out_dir / f"frame_{suffix}.ppm"

    width, height = (720, 1280) if aspect == "9:16" else (1280, 720)
    # Generate a clean studio slate frame (RGB #0F172A with #1D4ED8 top accent band) in pure Python
    header = f"P6\n{width} {height}\n255\n".encode("ascii")
    accent_row = b"\x1d\x4e\xd8" * width
    bg_row = b"\x0f\x17\x2a" * width
    band_rows = 16
    ppm_bytes = header + (accent_row * band_rows) + (bg_row * (height - band_rows))
    ppm_path.write_bytes(ppm_bytes)

    try:
        subprocess.run(
            [
                ffmpeg_exe,
                "-threads",
                "1",
                "-y",
                "-loop",
                "1",
                "-i",
                str(ppm_path),
                "-i",
                str(audio_wav_path),
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-tune",
                "stillimage",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-pix_fmt",
                "yuv420p",
                "-shortest",
                str(mp4_path),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=60,
        )
        ppm_path.unlink(missing_ok=True)
        return str(mp4_path) if mp4_path.exists() else None
    except Exception:
        ppm_path.unlink(missing_ok=True)
        return None
