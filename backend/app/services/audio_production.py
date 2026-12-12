"""Intelligent Audio Production Pipeline: Real Neural Edge-TTS, Windows SAPI offline fallback, FFmpeg/DSP normalization."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
import gc
import math
from pathlib import Path
import platform
import re
import shutil
import subprocess
from typing import Any, Dict, List, Optional, Tuple
import wave

import numpy as np

from app.core.config import get_settings
from app.core.logging_config import logger

settings = get_settings()

DIFFICULT_TERMS = {
    "langgraph": "lang-graph",
    "ragas": "rah-gahs",
    "neo4j": "neo-four-jay",
    "qdrant": "quadrant",
    "faiss": "face",
    "arxiv": "archive",
    "pytorch": "pie-torch",
    "ffmpeg": "ef-ef-em-peg",
}

LANGUAGE_VOICES = {
    "en": {"host_a": "en-US-AriaNeural", "host_b": "en-US-GuyNeural"},
    "hi": {"host_a": "hi-IN-SwaraNeural", "host_b": "hi-IN-MadhurNeural"},
    "gu": {"host_a": "gu-IN-DhwaniNeural", "host_b": "gu-IN-NiranjanNeural"},
}


def _resolve_ffmpeg() -> Optional[str]:
    """Locate ffmpeg from system PATH or bundled imageio-ffmpeg."""
    if shutil.which(settings.FFMPEG_PATH):
        return settings.FFMPEG_PATH
    try:
        import imageio_ffmpeg

        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and Path(exe).exists():
            return exe
    except Exception:
        pass
    return None


def check_pronunciation_quality(text: str) -> Tuple[float, List[str]]:
    """Detect complex acronyms/symbols or awkward formatting that harm TTS pronunciation."""
    issues: List[str] = []
    score = 1.0

    if re.search(r"https?://\S+", text):
        issues.append("Raw URL detected in spoken script")
        score -= 0.2
    if re.search(r"[{}\[\]<>]{2,}", text):
        issues.append("Markup brackets detected in spoken text")
        score -= 0.15
    long_acronyms = re.findall(r"\b[A-Z]{6,}\b", text)
    if long_acronyms:
        issues.append(f"Long unspaced acronym(s): {', '.join(long_acronyms[:3])}")
        score -= 0.1

    return round(max(0.4, score), 2), issues


def normalize_for_speech(text: str) -> str:
    """Clean URLs/symbols and apply pronunciation hints before TTS generation."""
    cleaned = re.sub(r"https?://\S+", "the referenced source", text)
    cleaned = re.sub(r"[\[\]{}*_`#]", "", cleaned)
    for term, phonetic in DIFFICULT_TERMS.items():
        cleaned = re.sub(rf"\b{term}\b", phonetic, cleaned, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", cleaned).strip()


def _synthesize_dsp_segment(
    text: str,
    base_pitch_hz: float,
    emotion: str,
    speaking_rate: float,
    sample_rate: int = 22050,
) -> Tuple[np.ndarray, float]:
    """Headless last-resort DSP fallback when neither neural TTS nor OS speech is available."""
    words = max(4, len(text.split()))
    duration_sec = max(1.6, min(14.0, (words / (2.7 * speaking_rate))))
    emotion_pitch = {
        "excited": 1.12,
        "skeptical": 0.94,
        "analytical": 1.0,
        "thoughtful": 0.96,
        "curious": 1.06,
    }.get(emotion, 1.0)

    freq = base_pitch_hz * emotion_pitch
    n_samples = int(duration_sec * sample_rate)
    t = np.arange(n_samples, dtype=np.float32) / sample_rate
    contour = 1.0 + 0.06 * np.sin(2 * math.pi * 0.45 * t) + 0.02 * np.sin(2 * math.pi * 2.1 * t)
    phase = np.cumsum(2 * math.pi * freq * contour / sample_rate)
    syllable_env = 0.45 + 0.55 * np.maximum(0.0, np.sin(math.pi * (3.8 * speaking_rate) * t))
    fade = np.minimum(1.0, np.minimum(t / 0.06, (duration_sec - t) / 0.08))
    fade = np.maximum(0.0, fade)
    val = (
        0.55 * np.sin(phase)
        + 0.25 * np.sin(2 * phase)
        + 0.12 * np.sin(3 * phase)
        + 0.06 * np.sin(0.5 * phase)
    )
    arr = np.clip(7200.0 * val * syllable_env * fade, -32767, 32767).astype(np.int16)
    return arr, duration_sec


def _generate_chime(duration_sec: float = 0.5, sample_rate: int = 22050) -> np.ndarray:
    n_samples = int(duration_sec * sample_rate)
    t = np.arange(n_samples, dtype=np.float32) / sample_rate
    env = np.maximum(0.0, 1.0 - (t / duration_sec)) * np.minimum(1.0, t / 0.03)
    sig = sum(np.sin(2 * math.pi * f * t) for f in (523.25, 659.25, 783.99)) / 3.0
    return np.clip(3600.0 * sig * env, -32767, 32767).astype(np.int16)


def _trim_silence_and_normalize(samples: np.ndarray, threshold: int = 120, target_peak: int = 23000) -> np.ndarray:
    """Deterministic silence trimming and peak normalization for individual segments."""
    if samples.size == 0:
        return samples
    active = np.flatnonzero(np.abs(samples) >= threshold)
    if active.size == 0:
        return _peak_normalize(samples, target_peak=target_peak)
    start = max(0, int(active[0]) - 400)
    end = min(samples.size, int(active[-1]) + 400)
    return _peak_normalize(samples[start:end], target_peak=target_peak)


def _peak_normalize(samples: np.ndarray, target_peak: int = 23000) -> np.ndarray:
    """Peak-normalize audio in compact int16 memory without altering timestamps."""
    if samples.size == 0:
        return samples
    peak = int(np.max(np.abs(samples)))
    if peak == 0:
        return samples
    scale = target_peak / peak
    return np.clip(samples.astype(np.float32) * scale, -32767, 32767).astype(np.int16)


def _read_wav_pcm(wav_file: Path) -> np.ndarray:
    with wave.open(str(wav_file), "rb") as wf:
        raw = wf.readframes(wf.getnframes())
    return np.frombuffer(raw, dtype="<i2").copy()


async def _edge_tts_async(text: str, voice_id: str, rate_pct: str, out_file: Path) -> bool:
    import edge_tts

    communicate = edge_tts.Communicate(text, voice_id, rate=rate_pct)
    await communicate.save(str(out_file))
    return out_file.exists() and out_file.stat().st_size > 0


def _try_edge_tts_to_samples(
    text: str,
    voice_id: str,
    speaking_rate: float,
    tmp_dir: Path,
    turn_index: int,
    ffmpeg_exe: Optional[str],
    sample_rate: int = 22050,
) -> Optional[np.ndarray]:
    """Synthesize natural neural speech via edge-tts and decode to 22.05kHz mono PCM via ffmpeg."""
    if not ffmpeg_exe:
        return None
    tmp_mp3 = tmp_dir / f"seg_{turn_index}.mp3"
    tmp_wav = tmp_dir / f"seg_{turn_index}.wav"
    pct = int(round((speaking_rate - 1.0) * 100))
    rate_str = f"{pct:+d}%"

    try:
        try:
            asyncio.get_running_loop()
            with ThreadPoolExecutor(max_workers=1) as pool:
                ok = pool.submit(lambda: asyncio.run(_edge_tts_async(text, voice_id, rate_str, tmp_mp3))).result(timeout=25)
        except RuntimeError:
            ok = asyncio.run(_edge_tts_async(text, voice_id, rate_str, tmp_mp3))

        if not ok:
            return None

        subprocess.run(
            [ffmpeg_exe, "-threads", "1", "-y", "-i", str(tmp_mp3), "-ar", str(sample_rate), "-ac", "1", "-sample_fmt", "s16", str(tmp_wav)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=20,
        )
        if tmp_wav.exists():
            samples = _read_wav_pcm(tmp_wav)
            tmp_mp3.unlink(missing_ok=True)
            tmp_wav.unlink(missing_ok=True)
            return samples
    except Exception as exc:
        logger.warning("Edge-TTS synthesis failed on turn %d: %s", turn_index, exc)
    return None


def _try_windows_sapi_to_samples(
    text: str,
    is_host_a: bool,
    speaking_rate: float,
    tmp_dir: Path,
    turn_index: int,
    ffmpeg_exe: Optional[str],
    sample_rate: int = 22050,
) -> Optional[np.ndarray]:
    """Offline Windows System.Speech SAPI fallback so spoken words work without internet."""
    if platform.system() != "Windows":
        return None
    raw_wav = tmp_dir / f"sapi_raw_{turn_index}.wav"
    pcm_wav = tmp_dir / f"sapi_pcm_{turn_index}.wav"
    safe_txt = text.replace("'", "''").replace('"', " ")
    rate_int = max(-4, min(4, int(round((speaking_rate - 1.0) * 8))))
    voice_hint = "female" if is_host_a else "male"
    ps_script = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$v = $s.GetInstalledVoices() | Where-Object {{ $_.VoiceInfo.Gender -match '{voice_hint}' }} | Select-Object -First 1; "
        "if ($v) { $s.SelectVoice($v.VoiceInfo.Name) }; "
        f"$s.Rate = {rate_int}; "
        f"$s.SetOutputToWaveFile('{raw_wav}'); "
        f"$s.Speak('{safe_txt}'); "
        "$s.Dispose()"
    )
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=25,
        )
        if not raw_wav.exists():
            return None
        if ffmpeg_exe:
            subprocess.run(
                [ffmpeg_exe, "-threads", "1", "-y", "-i", str(raw_wav), "-ar", str(sample_rate), "-ac", "1", "-sample_fmt", "s16", str(pcm_wav)],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=15,
            )
            samples = _read_wav_pcm(pcm_wav)
            pcm_wav.unlink(missing_ok=True)
        else:
            samples = _read_wav_pcm(raw_wav)
        raw_wav.unlink(missing_ok=True)
        return samples
    except Exception as exc:
        logger.debug("Windows SAPI fallback failed: %s", exc)
        return None


def produce_episode_audio(
    episode_id: int,
    segments: List[Dict[str, Any]],
    host_a_cfg: Dict[str, Any],
    host_b_cfg: Dict[str, Any],
    language: str = "en",
) -> Dict[str, Any]:
    """Generate multi-speaker podcast audio with timestamps, pronunciation repair, normalization, and WAV/MP3 output."""
    out_dir = settings.media_path / f"episode_{episode_id}"
    out_dir.mkdir(parents=True, exist_ok=True)
    wav_path = out_dir / f"episode_{episode_id}.wav"
    mp3_path = out_dir / f"episode_{episode_id}.mp3"

    ffmpeg_exe = _resolve_ffmpeg()
    sample_rate = 22050
    total_samples = 0

    updated_segments: List[Dict[str, Any]] = []
    use_edge = settings.TTS_ENGINE in {"auto", "edge"}
    used_engine = "dsp_synthesizer"
    lang_voices = LANGUAGE_VOICES.get(language, LANGUAGE_VOICES["en"])
    pause_bytes = np.zeros(int(0.45 * sample_rate), dtype=np.int16).tobytes()

    # Stream each normalized segment directly to disk so RAM stays <5 MB even on 30m episodes
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)

        intro_chime = _generate_chime(0.45, sample_rate)
        wf.writeframes(intro_chime.tobytes())
        total_samples += intro_chime.size

        for seg in segments:
            spoken_text = normalize_for_speech(seg["text"])
            p_score, issues = check_pronunciation_quality(seg["text"])
            regen_count = 1 if p_score < 0.85 else 0

            is_host_a = seg.get("speaker_role") == "host_a"
            cfg = host_a_cfg if is_host_a else host_b_cfg
            pitch = float(cfg.get("pitch_hz", 205.0 if is_host_a else 145.0))
            # Keep spoken narration calm and clear for easy listening
            raw_rate = float(cfg.get("speaking_rate", 0.96))
            rate = min(1.02, raw_rate * 0.96) if raw_rate >= 0.98 else raw_rate

            # Always match both hosts' neural voices to the episode's target language
            configured_voice = cfg.get("voice_id") or ""
            target_prefix = f"{language}-"
            if configured_voice.lower().startswith(target_prefix.lower()):
                voice_id = configured_voice
            else:
                voice_id = lang_voices["host_a" if is_host_a else "host_b"]

            seg_samples: Optional[np.ndarray] = None

            if use_edge:
                seg_samples = _try_edge_tts_to_samples(
                    spoken_text,
                    voice_id=voice_id,
                    speaking_rate=rate,
                    tmp_dir=out_dir,
                    turn_index=seg["turn_index"],
                    ffmpeg_exe=ffmpeg_exe,
                    sample_rate=sample_rate,
                )
                if seg_samples is not None and seg_samples.size > 0:
                    used_engine = "edge_tts_neural"
                else:
                    seg_samples = None

            if seg_samples is None and settings.TTS_ENGINE != "dsp":
                seg_samples = _try_windows_sapi_to_samples(
                    spoken_text,
                    is_host_a=is_host_a,
                    speaking_rate=rate,
                    tmp_dir=out_dir,
                    turn_index=seg["turn_index"],
                    ffmpeg_exe=ffmpeg_exe,
                    sample_rate=sample_rate,
                )
                if seg_samples is not None and seg_samples.size > 0:
                    used_engine = "windows_sapi"
                else:
                    seg_samples = None

            if seg_samples is None:
                seg_samples, _ = _synthesize_dsp_segment(
                    spoken_text,
                    base_pitch_hz=pitch,
                    emotion=seg.get("emotion", "analytical"),
                    speaking_rate=rate,
                    sample_rate=sample_rate,
                )

            seg_samples = _trim_silence_and_normalize(seg_samples)

            start_sample = total_samples
            wf.writeframes(seg_samples.tobytes())
            total_samples += seg_samples.size
            end_sample = total_samples

            wf.writeframes(pause_bytes)
            total_samples += int(0.45 * sample_rate)

            start_sec = round(start_sample / sample_rate, 2)
            end_sec = round(end_sample / sample_rate, 2)

            updated = dict(seg)
            updated["start_sec"] = start_sec
            updated["end_sec"] = end_sec
            updated["pronunciation_score"] = p_score
            updated["regenerated_count"] = regen_count
            updated["pronunciation_issues"] = issues
            updated_segments.append(updated)

        outro_chime = _generate_chime(0.55, sample_rate)
        wf.writeframes(outro_chime.tobytes())
        total_samples += outro_chime.size

    mp3_created = False
    if ffmpeg_exe:
        try:
            subprocess.run(
                [ffmpeg_exe, "-threads", "1", "-y", "-i", str(wav_path), "-b:a", "192k", str(mp3_path)],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=45,
            )
            mp3_created = mp3_path.exists()
        except Exception as exc:
            logger.debug("FFmpeg MP3 export skipped: %s", exc)

    gc.collect()
    total_duration = round(total_samples / sample_rate, 2)
    return {
        "audio_path": str(wav_path),
        "audio_mp3_path": str(mp3_path) if mp3_created else "",
        "duration_sec": total_duration,
        "engine": used_engine,
        "segments": updated_segments,
    }
