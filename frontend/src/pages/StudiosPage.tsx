import React, { useEffect, useRef, useState } from "react";
import { Check, Copy, Download, Film, Mic, Pause, Play, Share2, Sliders, Trash2, UserPlus } from "lucide-react";
import { api } from "../api/client";
import { EpisodeDetail, EpisodeSummary, HostProfile } from "../types";

interface Props {
  episodeId: number;
  episodes?: EpisodeSummary[];
  onSelectEpisode?: (id: number) => void;
}

export const StudiosPage: React.FC<Props> = ({ episodeId, episodes = [], onSelectEpisode }) => {
  const [hosts, setHosts] = useState<HostProfile[]>([]);
  const [detail, setDetail] = useState<EpisodeDetail | null>(null);
  const [name, setName] = useState("");
  const [roleType, setRoleType] = useState("skeptic");
  const [language, setLanguage] = useState("en");
  const [pitchHz, setPitchHz] = useState(175);
  const [speakingRate, setSpeakingRate] = useState(1.0);
  const [persona, setPersona] = useState("");
  const [activeRepurposeTab, setActiveRepurposeTab] = useState("blog_article");
  const [aspectRatio, setAspectRatio] = useState<"16:9" | "9:16">("16:9");
  const [currentTime, setCurrentTime] = useState(0);
  const [videoPlaying, setVideoPlaying] = useState(false);
  const [copied, setCopied] = useState(false);
  const [hostMsg, setHostMsg] = useState("");
  const videoAudioRef = useRef<HTMLAudioElement | null>(null);

  const loadAll = () => {
    api.listHosts().then(setHosts).catch(() => {});
    api.getEpisode(episodeId).then(setDetail).catch(() => {
      if (episodes.length > 0 && episodes[0].id !== episodeId && onSelectEpisode) {
        onSelectEpisode(episodes[0].id);
      }
    });
  };

  useEffect(() => {
    loadAll();
  }, [episodeId]);

  const handleCreateHost = async (e: React.FormEvent) => {
    e.preventDefault();
    const createdName = name.trim();
    await api.createHost({
      name: createdName,
      role_type: roleType,
      language,
      persona_description: persona || "Custom AI Digital Twin presenter",
      pitch_hz: pitchHz,
      speaking_rate: speakingRate,
      voice_id:
        language === "hi"
          ? "hi-IN-SwaraNeural"
          : language === "gu"
          ? "gu-IN-DhwaniNeural"
          : roleType === "curious"
          ? "en-US-GuyNeural"
          : "en-US-AriaNeural",
      avatar_color: "#1d4ed8",
    });
    setName("");
    setPersona("");
    setHostMsg(`Saved AI Digital Twin "${createdName}". Available in Create Podcast.`);
    setTimeout(() => setHostMsg(""), 4000);
    loadAll();
  };

  const handleDeleteHost = async (id: number) => {
    await api.deleteHost(id);
    loadAll();
  };

  const repurposed = detail?.episode.repurposed_content || {};
  const storyboard = detail?.episode.video_storyboard || {};
  const scenes: any[] = storyboard.scenes || [];
  const activeScene =
    scenes.find((s) => currentTime >= s.start_sec && currentTime <= s.end_sec) || scenes[0];

  const activeText = (() => {
    const val = repurposed[activeRepurposeTab];
    if (Array.isArray(val)) return val.join("\n\n");
    return val || "Generate an episode to unlock repurposed outputs.";
  })();

  const handleCopy = () => {
    navigator.clipboard.writeText(activeText);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  const handleDownloadMd = () => {
    const blob = new Blob([activeText], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `episode_${episodeId}_${activeRepurposeTab}.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-bold text-slate-100">
          <Sliders className="h-6 w-6 text-blue-400" /> AI Host, Video & Content Repurposing Studios
        </h1>
        <p className="text-sm text-slate-400">
          Configure Digital Twin presenters, preview synchronized 16:9 / 9:16 video captions, and export multi-channel written assets.
        </p>
      </div>

      {/* Host Personality Studio */}
      <div className="grid gap-6 lg:grid-cols-2">
        <form onSubmit={handleCreateHost} className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/90 p-5 shadow-sm">
          <h2 className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wide text-slate-200">
            <UserPlus className="h-4 w-4 text-blue-400" /> Create AI Digital Twin Host
          </h2>
          <div className="grid grid-cols-3 gap-2">
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Host Name"
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 placeholder:text-slate-500 focus:border-blue-500 focus:outline-none"
              required
            />
            <select
              value={roleType}
              onChange={(e) => setRoleType(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-sm text-slate-100 focus:border-blue-500 focus:outline-none"
            >
              <option value="analytical">Analytical</option>
              <option value="curious">Curious</option>
              <option value="skeptic">Skeptic</option>
              <option value="storyteller">Storyteller</option>
            </select>
            <select
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-sm text-slate-100 focus:border-blue-500 focus:outline-none"
            >
              <option value="en">English</option>
              <option value="hi">Hindi</option>
              <option value="gu">Gujarati</option>
            </select>
          </div>
          <textarea
            rows={2}
            value={persona}
            onChange={(e) => setPersona(e.target.value)}
            placeholder="Personality traits, domain expertise, and speaking style..."
            className="w-full rounded-lg border border-slate-700 bg-slate-950 p-2.5 text-sm text-slate-100 placeholder:text-slate-500 focus:border-blue-500 focus:outline-none"
          />
          <div className="grid grid-cols-2 gap-3 text-xs font-medium text-slate-300">
            <label>
              Voice Pitch ({pitchHz} Hz)
              <input type="range" min={100} max={280} value={pitchHz} onChange={(e) => setPitchHz(Number(e.target.value))} className="w-full accent-blue-500" />
            </label>
            <label>
              Speaking Rate ({speakingRate}x)
              <input type="range" min={0.8} max={1.3} step={0.05} value={speakingRate} onChange={(e) => setSpeakingRate(Number(e.target.value))} className="w-full accent-blue-500" />
            </label>
          </div>
          <div className="flex items-center gap-3 pt-1">
            <button className="rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-500">
              Save AI Host Twin
            </button>
            {hostMsg && <span className="text-xs font-medium text-emerald-400">{hostMsg}</span>}
          </div>
        </form>

        <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/90 p-5 shadow-sm">
          <h2 className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wide text-slate-200">
            <Mic className="h-4 w-4 text-blue-400" /> Active Presenters ({hosts.length})
          </h2>
          <div className="grid max-h-[272px] gap-2.5 overflow-y-auto pr-1">
            {hosts.map((h) => (
              <div key={h.id} className="flex items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/70 p-3 text-xs">
                <div className="flex min-w-0 items-center gap-3">
                  <div
                    className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-xs font-bold text-white"
                    style={{ backgroundColor: h.avatar_color }}
                  >
                    {h.name.slice(0, 2).toUpperCase()}
                  </div>
                  <div className="min-w-0">
                    <div className="truncate font-semibold text-slate-100">
                      {h.name} <span className="text-blue-400">({h.role_type})</span>
                    </div>
                    <div className="truncate text-slate-400">{h.speaking_style}</div>
                  </div>
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-slate-300">
                    {h.pitch_hz}Hz · {h.speaking_rate}x
                  </span>
                  <span className="font-mono text-[11px] font-semibold text-slate-300">{h.language.toUpperCase()}</span>
                  {h.is_default ? (
                    <span className="rounded bg-blue-500/15 px-1.5 py-0.5 text-[10px] font-medium text-blue-300">Core</span>
                  ) : (
                    <button
                      onClick={() => handleDeleteHost(h.id)}
                      title="Delete custom host"
                      className="rounded p-1 text-slate-400 hover:bg-rose-500/10 hover:text-rose-400"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Synchronized Video Studio & Content Repurposing */}
      {detail && (
        <div className="grid gap-6 lg:grid-cols-2">
          <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/90 p-5 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wide text-slate-200">
                <Film className="h-4 w-4 text-blue-400" /> Synchronized Video & Captions Preview
              </h2>
              <div className="flex items-center gap-1.5">
                <button
                  onClick={() => setAspectRatio("16:9")}
                  className={`rounded px-2 py-1 text-xs font-medium ${aspectRatio === "16:9" ? "bg-blue-600 text-white" : "bg-slate-800 text-slate-300 hover:bg-slate-700"}`}
                >
                  YouTube 16:9
                </button>
                <button
                  onClick={() => setAspectRatio("9:16")}
                  className={`rounded px-2 py-1 text-xs font-medium ${aspectRatio === "9:16" ? "bg-blue-600 text-white" : "bg-slate-800 text-slate-300 hover:bg-slate-700"}`}
                >
                  Shorts 9:16
                </button>
                <a
                  href={`/api/v1/episodes/${episodeId}/captions.srt`}
                  className="rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs font-medium text-slate-200 hover:bg-slate-700"
                >
                  SRT
                </a>
                <a
                  href={`/api/v1/episodes/${episodeId}/video.mp4?aspect=${aspectRatio}`}
                  className="rounded bg-blue-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-blue-500"
                >
                  Download MP4
                </a>
              </div>
            </div>

            {/* Live Video Preview Stage */}
            <div className="flex justify-center rounded-lg border border-slate-800 bg-slate-950 p-4">
              <div
                className={`relative flex flex-col justify-between rounded-lg border border-slate-800/80 bg-[#020617] p-5 text-white transition-all ${
                  aspectRatio === "16:9" ? "aspect-video w-full" : "aspect-[9/16] w-60"
                }`}
              >
                <div className="flex items-center justify-between text-[11px] text-slate-400">
                  <span className="font-semibold uppercase tracking-wider text-blue-400">AUDIBLE STUDIO</span>
                  <span>{aspectRatio}</span>
                </div>
                <div className="flex flex-col items-center justify-center gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      if (!videoAudioRef.current) return;
                      if (videoAudioRef.current.paused) videoAudioRef.current.play().catch(() => {});
                      else videoAudioRef.current.pause();
                    }}
                    className={`flex h-14 w-14 items-center justify-center rounded-full border-2 border-blue-500 bg-slate-800 text-sm font-bold transition ${
                      videoPlaying ? "ring-4 ring-blue-500/40 animate-pulse" : "hover:bg-slate-700"
                    }`}
                    title="Play / Pause Synchronized Preview"
                  >
                    {videoPlaying ? <Pause className="h-5 w-5" /> : <Play className="ml-0.5 h-5 w-5" />}
                  </button>
                  <div className="text-xs font-semibold text-white">{activeScene?.speaker || "Host"}</div>
                  <div className="text-[10px] uppercase text-blue-300">{activeScene?.emotion || "analytical"}</div>
                </div>
                <div className="rounded bg-slate-900/90 p-2.5 text-center text-xs leading-snug text-slate-100">
                  {activeScene?.caption || detail.episode.title}
                </div>
              </div>
            </div>

            <audio
              ref={videoAudioRef}
              controls
              onPlay={() => setVideoPlaying(true)}
              onPause={() => setVideoPlaying(false)}
              onTimeUpdate={(e) => setCurrentTime(e.currentTarget.currentTime)}
              src={`/api/v1/episodes/${episodeId}/audio`}
              className="w-full"
            />

            {detail.episode.has_cover && (
              <div className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/70 p-2.5 text-xs">
                <span className="font-medium text-slate-300">Episode Cover Art SVG Ready</span>
                <a href={`/api/v1/episodes/${episodeId}/cover`} target="_blank" rel="noreferrer" className="font-semibold text-blue-400 hover:underline">
                  View / Download Cover
                </a>
              </div>
            )}
          </div>

          <div className="flex flex-col space-y-3 rounded-xl border border-slate-800 bg-slate-900/90 p-5 shadow-sm">
            <div className="flex items-center justify-between">
              <h2 className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wide text-slate-200">
                <Share2 className="h-4 w-4 text-blue-400" /> Content Repurposing Pack
              </h2>
              <div className="flex gap-1.5">
                <button
                  onClick={handleCopy}
                  className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs font-medium text-slate-200 hover:bg-slate-700"
                >
                  {copied ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
                  {copied ? "Copied" : "Copy"}
                </button>
                <button
                  onClick={handleDownloadMd}
                  className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs font-medium text-slate-200 hover:bg-slate-700"
                >
                  <Download className="h-3.5 w-3.5" /> .MD
                </button>
              </div>
            </div>
            <div className="flex flex-wrap gap-1.5 text-xs">
              {[
                ["blog_article", "Blog Post"],
                ["newsletter", "Newsletter"],
                ["linkedin_post", "LinkedIn"],
                ["instagram_caption", "Instagram"],
                ["social_thread", "Social Thread"],
                ["research_notes", "Research Notes"],
                ["full_transcript", "Transcript"],
              ].map(([key, label]) => (
                <button
                  key={key}
                  onClick={() => setActiveRepurposeTab(key)}
                  className={`rounded-lg px-2.5 py-1 font-medium ${
                    activeRepurposeTab === key ? "bg-blue-600 text-white" : "bg-slate-800 text-slate-300 hover:bg-slate-700"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
            <pre className="max-h-96 flex-1 overflow-y-auto whitespace-pre-wrap rounded-lg border border-slate-800 bg-slate-950/70 p-4 text-xs leading-relaxed text-slate-200">
              {activeText}
            </pre>
          </div>
        </div>
      )}
    </div>
  );
};
