import React, { useEffect, useRef, useState } from "react";
import {
  Bookmark,
  BookOpen,
  Check,
  CheckCircle2,
  Copy,
  Download,
  Edit3,
  GitBranch,
  GraduationCap,
  HelpCircle,
  Lightbulb,
  ListChecks,
  Pause,
  Play,
  Plus,
  RotateCcw,
  Save,
  Send,
  Sparkles,
  Trash2,
  Volume2,
  XCircle,
} from "lucide-react";
import { api } from "../api/client";
import { ChatMessage, EpisodeDetail, EpisodeSummary, ScriptSegment, User } from "../types";

interface MicroQuizQuestion {
  id: number;
  concept: string;
  difficulty: string;
  question: string;
  options: { key: string; text: string }[];
  correct_key: string;
  explanation: string;
}

interface Props {
  episodeId: number;
  episodes?: EpisodeSummary[];
  user?: User | null;
  onSelectEpisode?: (id: number) => void;
  onFollowUpStarted?: (jobId: string, episodeId: number) => void;
}

const WAVE_BARS = [
  24, 42, 68, 54, 82, 46, 62, 90, 74, 38, 56, 78, 64, 40, 88, 70, 50, 84, 60, 44, 76,
  92, 58, 48, 80, 66, 36, 72, 86, 52, 64, 42, 74, 58, 46, 68, 54, 38, 60, 44, 32, 26,
];

export const PlayerTraceabilityPage: React.FC<Props> = ({
  episodeId,
  episodes = [],
  user,
  onSelectEpisode,
  onFollowUpStarted,
}) => {
  const [detail, setDetail] = useState<EpisodeDetail | null>(null);
  const [loadError, setLoadError] = useState("");
  const [isPlayingAudio, setIsPlayingAudio] = useState(false);
  const [durationSec, setDurationSec] = useState(0);
  const [selectedSegment, setSelectedSegment] = useState<ScriptSegment | null>(null);
  const [editingSegId, setEditingSegId] = useState<number | null>(null);
  const [editDraft, setEditDraft] = useState("");
  const [addingTurn, setAddingTurn] = useState(false);
  const [newTurnSpeaker, setNewTurnSpeaker] = useState("host_b");
  const [newTurnText, setNewTurnText] = useState("");
  const [workspaceTab, setWorkspaceTab] = useState<"transcript" | "notes" | "quiz">("transcript");
  const [currentTime, setCurrentTime] = useState(0);
  const [playbackRate, setPlaybackRate] = useState(1);
  const [lessonProgressPct, setLessonProgressPct] = useState<number>(() => {
    try {
      return Math.max(0, Math.min(100, Number(localStorage.getItem(`audible_progress_${episodeId}`) || 0)));
    } catch {
      return 0;
    }
  });
  const [quizQuestions, setQuizQuestions] = useState<MicroQuizQuestion[]>([]);
  const [quizAnswers, setQuizAnswers] = useState<Record<number, string>>({});
  const [quizSubmitted, setQuizSubmitted] = useState(false);
  const [notesCopied, setNotesCopied] = useState(false);
  const [bookmarks, setBookmarks] = useState<number[]>(() => {
    try {
      return JSON.parse(localStorage.getItem(`audible_bookmarks_${episodeId}`) || "[]");
    } catch {
      return [];
    }
  });
  const [audioVer, setAudioVer] = useState(1);
  const [chatHistory, setChatHistory] = useState<ChatMessage[]>([]);
  const [chatInput, setChatInput] = useState("");
  const [chatMode, setChatMode] = useState("qa");
  const [sendingChat, setSendingChat] = useState(false);
  const [audioMsg, setAudioMsg] = useState("");
  const audioRef = useRef<HTMLAudioElement | null>(null);

  const loadEpisode = () => {
    setLoadError("");
    api.getEpisode(episodeId).then((data: EpisodeDetail) => {
      setDetail(data);
      if (data.segments.length > 0) {
        setSelectedSegment((prev) => {
          if (prev) {
            const updated = data.segments.find((s) => s.id === prev.id);
            if (updated) return updated;
          }
          return data.segments[0];
        });
      }
    }).catch((err: any) => {
      if (episodes.length > 0 && episodes[0].id !== episodeId && onSelectEpisode) {
        onSelectEpisode(episodes[0].id);
      } else {
        setDetail(null);
        setLoadError(err?.message || "Episode not found");
      }
    });
    api.getChat(episodeId).then(setChatHistory).catch(() => {});
    api.getMicroQuiz(episodeId).then((res) => {
      setQuizQuestions(res.questions || []);
      setQuizAnswers({});
      setQuizSubmitted(false);
    }).catch(() => {});
  };

  useEffect(() => {
    loadEpisode();
    try {
      setBookmarks(JSON.parse(localStorage.getItem(`audible_bookmarks_${episodeId}`) || "[]"));
      setLessonProgressPct(Math.max(0, Math.min(100, Number(localStorage.getItem(`audible_progress_${episodeId}`) || 0))));
    } catch {
      setBookmarks([]);
      setLessonProgressPct(0);
    }
  }, [episodeId]);

  const updateLessonProgress = (pct: number) => {
    const clamped = Math.max(0, Math.min(100, Math.round(pct)));
    setLessonProgressPct((prev) => {
      const next = Math.max(prev, clamped);
      try {
        localStorage.setItem(`audible_progress_${episodeId}`, String(next));
      } catch {
        // ignore storage failures
      }
      return next;
    });
  };

  const changeSpeed = (rate: number) => {
    setPlaybackRate(rate);
    if (audioRef.current) {
      audioRef.current.playbackRate = rate;
    }
  };

  const toggleBookmark = (segId: number) => {
    setBookmarks((prev) => {
      const next = prev.includes(segId) ? prev.filter((x) => x !== segId) : [...prev, segId];
      localStorage.setItem(`audible_bookmarks_${episodeId}`, JSON.stringify(next));
      return next;
    });
  };

  const jumpToTime = (sec: number) => {
    if (audioRef.current) {
      audioRef.current.currentTime = sec;
      audioRef.current.play().catch(() => {});
    }
  };

  const handleSaveEdit = async (seg: ScriptSegment) => {
    await api.updateSegment(episodeId, seg.id, { text: editDraft });
    setEditingSegId(null);
    loadEpisode();
  };

  const handleDeleteTurn = async (segId: number) => {
    await api.deleteSegment(episodeId, segId);
    loadEpisode();
  };

  const handleAddTurn = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTurnText.trim() || !detail) return;
    const speakerName =
      newTurnSpeaker === "host_a"
        ? detail.hosts.host_a?.name || "Dr. Aria Vance"
        : detail.hosts.host_b?.name || "Leo Sterling";
    await api.addSegment(episodeId, {
      speaker_name: speakerName,
      speaker_role: newTurnSpeaker,
      emotion: "curious",
      text: newTurnText,
    });
    setNewTurnText("");
    setAddingTurn(false);
    loadEpisode();
  };

  const handleReproduceAudio = async () => {
    setAudioMsg("Synthesizing neural multi-speaker audio...");
    try {
      const res = await api.reproduceAudio(episodeId);
      setAudioVer((v) => v + 1);
      setAudioMsg(`Audio rendered (${res.duration_sec}s via ${res.engine}).`);
      loadEpisode();
    } catch (err: any) {
      setAudioMsg(`Audio render failed: ${err.message}`);
    }
  };

  const handleSendChat = async (customText?: string, modeOverride?: string) => {
    const msg = (customText ?? chatInput).trim();
    if (!msg) return;
    setSendingChat(true);
    try {
      await api.sendChat(episodeId, msg, modeOverride || chatMode);
      if (!customText) setChatInput("");
      const updated = await api.getChat(episodeId);
      setChatHistory(updated);
    } finally {
      setSendingChat(false);
    }
  };

  const handleFollowUp = async (focus: string) => {
    const res = await api.followUpEpisode(episodeId, focus, 5);
    if (onFollowUpStarted) onFollowUpStarted(res.job_id, res.episode_id);
  };

  if (loadError) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900/90 p-8 text-center shadow-sm">
        <p className="text-sm font-semibold text-slate-200">{loadError}</p>
        {episodes.length > 0 && onSelectEpisode && (
          <button
            onClick={() => onSelectEpisode(episodes[0].id)}
            className="mt-3 rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-500"
          >
            Open Latest Episode (#{episodes[0].id})
          </button>
        )}
      </div>
    );
  }

  if (!detail) {
    return <div className="p-8 text-center text-sm text-slate-400">Loading episode traceability workspace...</div>;
  }

  const totalDur = durationSec || detail.episode.actual_duration_sec || 30;
  const progressRatio = Math.min(1, currentTime / Math.max(1, totalDur));

  const togglePlayPause = () => {
    if (!audioRef.current) return;
    if (audioRef.current.paused) {
      audioRef.current.play().catch(() => {});
    } else {
      audioRef.current.pause();
    }
  };

  const { episode, segments, claims } = detail;
  const learnerLevel = (user?.learning_level || episode.difficulty_level || "intermediate").toLowerCase();
  const learnerName = user?.full_name || user?.username || "Learner";

  // Build Personalized Notes in crisp bullet/point format
  const rawNoteLines = String(episode.repurposed_content?.research_notes || "")
    .split("\n")
    .map((line: string) => line.replace(/^[-•*]\s*/, "").trim())
    .filter(Boolean);
  const corePoints: string[] = [
    episode.research_brief?.core_thesis || episode.description,
    ...claims.slice(0, 3).map((c) => c.claim_text),
    ...rawNoteLines,
  ]
    .map((t) => (t || "").trim())
    .filter((t, idx, arr) => Boolean(t) && arr.findIndex((x) => x.toLowerCase().slice(0, 40) === t.toLowerCase().slice(0, 40)) === idx)
    .slice(0, 5);

  const tradeoffPoints: string[] = [
    ...(episode.contradictions || []).map((c) => `${c.topic || "Trade-off"}: ${c.side_b} — ${c.resolution}`),
    ...claims.filter((c) => c.opposing_view).map((c) => c.opposing_view),
  ]
    .map((t) => (t || "").trim())
    .filter((t, idx, arr) => Boolean(t) && arr.indexOf(t) === idx)
    .slice(0, 4);

  const personalizedFocusPoints: string[] =
    learnerLevel === "beginner"
      ? [
          `Start with the core big idea of ${episode.topic} before memorizing numbers.`,
          "Use the Analogy button in the Personal AI Tutor to visualize how the mechanism works.",
          "Try the 4-question Micro-Quiz right after listening to lock in the main concepts.",
        ]
      : learnerLevel === "expert"
      ? [
          `Evaluate the empirical boundaries and trade-offs of ${episode.topic} against baseline methods.`,
          "Ask the Personal AI Tutor to probe counterpoints, edge cases, or implementation bottlenecks.",
          "Complete the Micro-Quiz and generate a deep-dive follow-up lesson on any open sub-topic.",
        ]
      : [
          `Connect how ${episode.topic} works in practice to its real-world limitations.`,
          "Bookmark key turns in the Lesson Script and ask the Personal AI Tutor about any unclear step.",
          "Check your understanding with the personalized Micro-Quiz below.",
        ];

  const markdownNotes = [
    `# Personalized Study Notes: ${episode.title}`,
    `Prepared for ${learnerName} (${learnerLevel} level)`,
    "",
    "## Key Takeaways",
    ...corePoints.map((p) => `- ${p}`),
    ...(tradeoffPoints.length > 0 ? ["", "## Important Trade-offs & Watch-outs", ...tradeoffPoints.map((p) => `- ${p}`)] : []),
    "",
    `## Personalized Study Plan (${learnerLevel})`,
    ...personalizedFocusPoints.map((p) => `- ${p}`),
  ].join("\n");

  const handleCopyNotes = () => {
    navigator.clipboard.writeText(markdownNotes);
    setNotesCopied(true);
    setTimeout(() => setNotesCopied(false), 1800);
  };

  const handleDownloadNotes = () => {
    const blob = new Blob([markdownNotes], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `lesson_${episode.id}_personalized_notes.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const quizScore = quizQuestions.reduce((acc, q) => acc + (quizAnswers[q.id] === q.correct_key ? 1 : 0), 0);

  const pieR = 32;
  const pieInnerR = pieR / 2;
  const pieCircumference = 2 * Math.PI * pieInnerR;

  const lastMsg = chatHistory[chatHistory.length - 1];
  const quizActive = Boolean(
    lastMsg &&
      lastMsg.role === "assistant" &&
      (lastMsg.content.includes("A)") || lastMsg.content.includes("**A)**")) &&
      (lastMsg.content.includes("B)") || lastMsg.content.includes("**B)**"))
  );

  return (
    <div className="space-y-6">
      {/* Lesson Audio Player Toolbar + Lesson Completion Pie Chart */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/90 p-5 shadow-sm">
        <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-center">
          <div>
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="inline-flex items-center gap-1 rounded-full border border-blue-500/30 bg-blue-500/15 px-2.5 py-0.5 font-semibold text-blue-300">
                <BookOpen className="h-3 w-3" /> Lesson #{episode.id}
              </span>
              <span className="rounded-full border border-emerald-500/30 bg-emerald-500/15 px-2.5 py-0.5 font-semibold text-emerald-300">
                {lessonProgressPct}% Completed
              </span>
              <span className="capitalize text-slate-400">
                {episode.difficulty_level} · {episode.language.toUpperCase()} · {episode.actual_duration_sec.toFixed(1)}s
              </span>
            </div>
            <h1 className="mt-1.5 text-xl font-bold text-slate-100">{episode.title}</h1>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            {/* Lesson Completion Pie Chart */}
            <div className="flex items-center gap-3 rounded-xl border border-slate-800 bg-slate-950/80 px-3.5 py-2">
              <svg className="h-12 w-12 -rotate-90" viewBox="0 0 80 80" aria-label="Lesson Progress Pie Chart">
                <circle cx="40" cy="40" r={pieR} fill="#1e293b" />
                {lessonProgressPct > 0 && (
                  <circle
                    cx="40"
                    cy="40"
                    r={pieInnerR}
                    fill="none"
                    stroke="#10b981"
                    strokeWidth={pieR}
                    strokeDasharray={`${(lessonProgressPct / 100) * pieCircumference} ${pieCircumference}`}
                  />
                )}
              </svg>
              <div className="text-xs">
                <div className="font-bold text-slate-100">{lessonProgressPct}% Done</div>
                <div className="text-[10px] text-slate-400">{100 - lessonProgressPct}% Left</div>
                <div className="mt-0.5 flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => updateLessonProgress(100)}
                    className="text-[10px] font-semibold text-emerald-400 hover:underline"
                  >
                    Mark Complete
                  </button>
                  {lessonProgressPct > 0 && (
                    <button
                      type="button"
                      onClick={() => {
                        setLessonProgressPct(0);
                        localStorage.setItem(`audible_progress_${episodeId}`, "0");
                      }}
                      className="text-[10px] text-slate-500 hover:text-slate-300"
                    >
                      Reset
                    </button>
                  )}
                </div>
              </div>
            </div>

            <div className="flex flex-wrap gap-2">
              <button
                onClick={handleReproduceAudio}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-xs font-medium text-slate-200 hover:bg-slate-700"
              >
                <Volume2 className="h-4 w-4 text-blue-400" /> Re-Render Audio
              </button>
              <a
                href={`/api/v1/episodes/${episode.id}/audio?format=wav&v=${audioVer}`}
                className="rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-700"
              >
                Download WAV
              </a>
              <a
                href={`/api/v1/episodes/${episode.id}/audio?format=mp3&v=${audioVer}`}
                className="rounded-lg bg-blue-600 px-3 py-2 text-xs font-semibold text-white hover:bg-blue-500"
              >
                Download MP3
              </a>
            </div>
          </div>
        </div>

        <div className="mt-4 space-y-3">
          {/* Interactive Visual Waveform Scrubbing Stage */}
          <div className="flex items-center gap-4 rounded-xl border border-slate-800 bg-slate-950 p-4 text-white">
            <button
              onClick={togglePlayPause}
              className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-blue-600 text-white shadow-md transition hover:bg-blue-500"
              aria-label="Play or Pause"
            >
              {isPlayingAudio ? <Pause className="h-5 w-5" /> : <Play className="ml-0.5 h-5 w-5" />}
            </button>
            <div className="flex h-12 flex-1 items-end gap-1">
              {WAVE_BARS.map((h, idx) => {
                const barRatio = idx / WAVE_BARS.length;
                const active = barRatio <= progressRatio;
                return (
                  <button
                    key={idx}
                    type="button"
                    onClick={() => jumpToTime(barRatio * totalDur)}
                    title={`Jump to ${Math.round(barRatio * totalDur)}s`}
                    className={`flex-1 rounded-full transition-all ${
                      active ? "bg-blue-400" : "bg-slate-800 hover:bg-slate-600"
                    }`}
                    style={{ height: `${Math.max(20, h)}%` }}
                  />
                );
              })}
            </div>
            <div className="shrink-0 font-mono text-xs tabular-nums text-slate-300">
              {currentTime.toFixed(0)}s / {totalDur.toFixed(0)}s
            </div>
          </div>

          <audio
            ref={audioRef}
            controls
            onPlay={() => setIsPlayingAudio(true)}
            onPause={() => setIsPlayingAudio(false)}
            onEnded={() => updateLessonProgress(100)}
            onLoadedMetadata={(e) => setDurationSec(e.currentTarget.duration || 0)}
            onTimeUpdate={(e) => {
              const t = e.currentTarget.currentTime;
              setCurrentTime(t);
              if (totalDur > 0) {
                updateLessonProgress((t / totalDur) * 100);
              }
            }}
            src={`/api/v1/episodes/${episode.id}/audio?v=${audioVer}`}
            className="w-full"
          />
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="font-medium text-slate-400">Pace:</span>
              {[0.75, 1, 1.25, 1.5, 2].map((r) => (
                <button
                  key={r}
                  onClick={() => changeSpeed(r)}
                  className={`rounded px-2 py-0.5 font-mono font-semibold ${
                    playbackRate === r ? "bg-blue-600 text-white" : "bg-slate-800 text-slate-300 hover:bg-slate-700"
                  }`}
                >
                  {r}x
                </button>
              ))}
            </div>
            {segments.length >= 2 && (
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="font-medium text-slate-400">Lesson Chapters:</span>
                {[
                  { label: "Intro", seg: segments[0] },
                  { label: "Core Idea", seg: segments[Math.floor(segments.length * 0.35)] },
                  { label: "Deep Dive", seg: segments[Math.floor(segments.length * 0.7)] },
                  { label: "Summary", seg: segments[segments.length - 1] },
                ].map((ch, idx) => (
                  <button
                    key={idx}
                    onClick={() => {
                      setSelectedSegment(ch.seg);
                      jumpToTime(ch.seg.start_sec);
                    }}
                    className="rounded border border-slate-700 bg-slate-800 px-2 py-0.5 font-medium text-slate-300 hover:border-blue-500 hover:text-blue-400"
                  >
                    {ch.label} ({ch.seg.start_sec.toFixed(0)}s)
                  </button>
                ))}
              </div>
            )}
          </div>
          {audioMsg && <div className="text-xs font-medium text-blue-400">{audioMsg}</div>}
        </div>
      </div>

      {/* 2-Column Educational Classroom: Left Study Workspace + Right Personal AI Tutor Chatbot */}
      <div className="grid gap-6 xl:grid-cols-12">
        {/* Left (7 cols): Tabbed Study Workspace (Lesson Script + Personalized Notes + Micro-Quiz) */}
        <div className="flex flex-col rounded-2xl border border-slate-800 bg-slate-900/90 shadow-sm xl:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 bg-slate-950/70 px-4 py-2.5">
            <div className="flex flex-wrap gap-1.5 text-xs font-medium">
              {[
                ["transcript", "Lesson Script"],
                ["notes", "Personalized Notes"],
                ["quiz", `Micro-Quiz (${quizQuestions.length || 4} Q)`],
              ].map(([id, label]) => (
                <button
                  key={id}
                  onClick={() => setWorkspaceTab(id as any)}
                  className={`rounded-lg px-3 py-1.5 transition ${
                    workspaceTab === id
                      ? "bg-slate-800 font-semibold text-blue-400 shadow-sm ring-1 ring-blue-500/30"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
            {workspaceTab === "transcript" && (
              <button
                onClick={() => setAddingTurn(!addingTurn)}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
              >
                <Plus className="h-3.5 w-3.5 text-blue-400" /> Add Note / Turn
              </button>
            )}
            {workspaceTab === "notes" && (
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={handleCopyNotes}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs font-medium text-slate-200 hover:bg-slate-700"
                >
                  {notesCopied ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
                  {notesCopied ? "Copied" : "Copy"}
                </button>
                <button
                  type="button"
                  onClick={handleDownloadNotes}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs font-medium text-slate-200 hover:bg-slate-700"
                >
                  <Download className="h-3.5 w-3.5" /> .MD
                </button>
              </div>
            )}
          </div>

          {workspaceTab === "transcript" && (
            <>
              {addingTurn && (
                <form onSubmit={handleAddTurn} className="space-y-2 border-b border-slate-800 bg-slate-950/70 p-3 text-xs">
                  <div className="flex gap-2">
                    <select
                      value={newTurnSpeaker}
                      onChange={(e) => setNewTurnSpeaker(e.target.value)}
                      className="rounded border border-slate-700 bg-slate-900 px-2 py-1 text-slate-200"
                    >
                      <option value="host_a">{detail.hosts.host_a?.name || "Tutor"}</option>
                      <option value="host_b">{detail.hosts.host_b?.name || "Learner Co-Host"}</option>
                    </select>
                    <input
                      value={newTurnText}
                      onChange={(e) => setNewTurnText(e.target.value)}
                      placeholder="Add a lesson turn or note..."
                      className="flex-1 rounded border border-slate-700 bg-slate-900 px-2.5 py-1 text-slate-100 placeholder:text-slate-500"
                      required
                    />
                    <button className="rounded bg-blue-600 px-3 py-1 font-semibold text-white hover:bg-blue-500">Add</button>
                  </div>
                </form>
              )}

              <div className="max-h-[580px] space-y-2.5 overflow-y-auto p-4">
                {segments.map((seg) => {
                  const isPlaying = currentTime >= seg.start_sec && currentTime <= seg.end_sec && currentTime > 0;
                  const isSelected = selectedSegment?.id === seg.id;
                  return (
                    <div
                      key={seg.id}
                      onClick={() => setSelectedSegment(seg)}
                      className={`cursor-pointer rounded-xl border p-3.5 transition ${
                        isPlaying
                          ? "border-blue-500 bg-blue-500/15"
                          : isSelected
                          ? "border-blue-500/50 bg-slate-800/80"
                          : "border-slate-800 bg-slate-950/60 hover:border-slate-700"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2 text-xs">
                        <div className="flex flex-wrap items-center gap-2">
                          <span
                            className={`flex h-6 w-6 items-center justify-center rounded-full text-[10px] font-bold text-white ${
                              seg.speaker_role === "host_a" ? "bg-indigo-600" : "bg-cyan-600"
                            }`}
                          >
                            {seg.speaker_name.split(" ").map((w) => w[0]).join("").slice(0, 2)}
                          </span>
                          <span className="font-bold text-slate-100">{seg.speaker_name}</span>
                          <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] font-medium text-slate-300">
                            {seg.emotion}
                          </span>
                        </div>
                        <div className="flex items-center gap-2">
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              jumpToTime(seg.start_sec);
                            }}
                            className="font-mono text-[11px] font-semibold text-blue-400 hover:underline"
                          >
                            {seg.start_sec.toFixed(1)}s
                          </button>
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              setChatInput(`Explain what ${seg.speaker_name} meant here: "${seg.text.slice(0, 120)}"`);
                            }}
                            title="Ask Personal Tutor about this line"
                            className="text-slate-400 hover:text-blue-400"
                          >
                            <HelpCircle className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              toggleBookmark(seg.id);
                            }}
                            title="Bookmark study note"
                            className={bookmarks.includes(seg.id) ? "text-amber-400" : "text-slate-500 hover:text-amber-400"}
                          >
                            <Bookmark className="h-3.5 w-3.5" fill={bookmarks.includes(seg.id) ? "currentColor" : "none"} />
                          </button>
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              setEditingSegId(seg.id);
                              setEditDraft(seg.text);
                            }}
                            className="text-slate-500 hover:text-slate-200"
                          >
                            <Edit3 className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              handleDeleteTurn(seg.id);
                            }}
                            className="text-slate-500 hover:text-rose-400"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </div>

                      {editingSegId === seg.id ? (
                        <div className="mt-2 space-y-2" onClick={(e) => e.stopPropagation()}>
                          <textarea
                            rows={3}
                            value={editDraft}
                            onChange={(e) => setEditDraft(e.target.value)}
                            className="w-full rounded-lg border border-blue-500 bg-slate-900 p-2 text-xs text-slate-100"
                          />
                          <button
                            onClick={() => handleSaveEdit(seg)}
                            className="inline-flex items-center gap-1 rounded bg-blue-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-blue-500"
                          >
                            <Save className="h-3 w-3" /> Save Turn
                          </button>
                        </div>
                      ) : (
                        <p className="mt-1.5 text-sm leading-relaxed text-slate-300">{seg.text}</p>
                      )}
                    </div>
                  );
                })}
              </div>
            </>
          )}

          {workspaceTab === "notes" && (
            <div className="max-h-[580px] space-y-4 overflow-y-auto p-5 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-indigo-500/30 bg-indigo-500/10 p-3.5">
                <div>
                  <div className="text-sm font-bold text-slate-100">Personalized Notes for {learnerName}</div>
                  <div className="mt-0.5 text-[11px] text-indigo-300">
                    Tailored to your <span className="font-semibold capitalize">{learnerLevel}</span> level · Point-by-point study guide
                  </div>
                </div>
                <span className="rounded-full bg-indigo-500/20 px-2.5 py-0.5 text-[10px] font-bold uppercase text-indigo-200">
                  {learnerLevel}
                </span>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4">
                <h3 className="mb-2.5 text-xs font-bold uppercase tracking-wider text-blue-400">
                  Key Takeaways
                </h3>
                <ul className="space-y-2 text-sm text-slate-200">
                  {corePoints.map((pt, idx) => (
                    <li key={idx} className="flex items-start gap-2.5 leading-relaxed">
                      <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-blue-400" />
                      <span>{pt}</span>
                    </li>
                  ))}
                </ul>
              </div>

              {tradeoffPoints.length > 0 && (
                <div className="rounded-xl border border-amber-500/30 bg-amber-500/5 p-4">
                  <h3 className="mb-2.5 text-xs font-bold uppercase tracking-wider text-amber-300">
                    Important Trade-offs & Caveats
                  </h3>
                  <ul className="space-y-2 text-sm text-slate-200">
                    {tradeoffPoints.map((pt, idx) => (
                      <li key={idx} className="flex items-start gap-2.5 leading-relaxed">
                        <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-amber-400" />
                        <span>{pt}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/5 p-4">
                <h3 className="mb-2.5 text-xs font-bold uppercase tracking-wider text-emerald-400">
                  Personalized Study Tips ({learnerLevel})
                </h3>
                <ul className="space-y-2 text-sm text-slate-200">
                  {personalizedFocusPoints.map((pt, idx) => (
                    <li key={idx} className="flex items-start gap-2.5 leading-relaxed">
                      <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-emerald-400" />
                      <span>{pt}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          )}

          {workspaceTab === "quiz" && (
            <div className="max-h-[580px] space-y-4 overflow-y-auto p-5">
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3.5">
                <div>
                  <h3 className="text-sm font-bold text-slate-100">
                    Personalized Concept Micro-Quiz ({quizQuestions.length} Questions)
                  </h3>
                  <p className="text-[11px] text-emerald-300">
                    Tailored for <span className="font-semibold capitalize">{learnerLevel}</span> level to test your understanding of {episode.topic}
                  </p>
                </div>
                {quizSubmitted && (
                  <div className="flex items-center gap-2">
                    <span className="rounded-full bg-emerald-500/20 px-3 py-1 text-xs font-bold text-emerald-300">
                      Score: {quizScore} / {quizQuestions.length} ({Math.round((quizScore / Math.max(1, quizQuestions.length)) * 100)}%)
                    </span>
                    <button
                      type="button"
                      onClick={() => {
                        setQuizAnswers({});
                        setQuizSubmitted(false);
                      }}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs font-semibold text-slate-200 hover:bg-slate-700"
                    >
                      <RotateCcw className="h-3 w-3" /> Retake
                    </button>
                  </div>
                )}
              </div>

              {quizQuestions.map((q, qIdx) => {
                const picked = quizAnswers[q.id];
                const isCorrect = picked === q.correct_key;
                return (
                  <div key={q.id} className="space-y-2.5 rounded-xl border border-slate-800 bg-slate-950/70 p-4">
                    <div className="flex items-center justify-between gap-2 text-[11px]">
                      <span className="rounded bg-blue-500/15 px-2 py-0.5 font-semibold text-blue-300">
                        Q{qIdx + 1} · {q.concept}
                      </span>
                      {quizSubmitted && (
                        <span className={`inline-flex items-center gap-1 font-semibold ${isCorrect ? "text-emerald-400" : "text-rose-400"}`}>
                          {isCorrect ? <CheckCircle2 className="h-3.5 w-3.5" /> : <XCircle className="h-3.5 w-3.5" />}
                          {isCorrect ? "Correct" : `Answer: ${q.correct_key}`}
                        </span>
                      )}
                    </div>
                    <div className="text-sm font-semibold text-slate-100">{q.question}</div>
                    <div className="space-y-1.5">
                      {q.options.map((opt) => {
                        const selected = picked === opt.key;
                        let style = "border-slate-800 bg-slate-900 text-slate-300 hover:border-blue-500/50";
                        if (quizSubmitted) {
                          if (opt.key === q.correct_key) {
                            style = "border-emerald-500/60 bg-emerald-500/15 text-emerald-200";
                          } else if (selected && opt.key !== q.correct_key) {
                            style = "border-rose-500/60 bg-rose-500/15 text-rose-200";
                          }
                        } else if (selected) {
                          style = "border-blue-500 bg-blue-500/20 text-white";
                        }
                        return (
                          <button
                            key={opt.key}
                            type="button"
                            disabled={quizSubmitted}
                            onClick={() => setQuizAnswers((prev) => ({ ...prev, [q.id]: opt.key }))}
                            className={`flex w-full items-start gap-2.5 rounded-lg border px-3 py-2 text-left text-xs transition ${style}`}
                          >
                            <span className="font-mono font-bold">{opt.key})</span>
                            <span>{opt.text}</span>
                          </button>
                        );
                      })}
                    </div>
                    {quizSubmitted && (
                      <div className="rounded-lg border border-slate-800 bg-slate-900/90 p-2.5 text-xs text-slate-300">
                        <span className="font-semibold text-blue-400">Explanation:</span> {q.explanation}
                      </div>
                    )}
                  </div>
                );
              })}

              {quizQuestions.length > 0 && !quizSubmitted && (
                <button
                  type="button"
                  disabled={Object.keys(quizAnswers).length < quizQuestions.length}
                  onClick={() => {
                    setQuizSubmitted(true);
                    updateLessonProgress(Math.max(lessonProgressPct, 100));
                  }}
                  className="w-full rounded-xl bg-emerald-600 py-2.5 text-xs font-bold text-white transition hover:bg-emerald-500 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {Object.keys(quizAnswers).length < quizQuestions.length
                    ? `Answer all ${quizQuestions.length} questions to check (${Object.keys(quizAnswers).length}/${quizQuestions.length})`
                    : "Submit & Check My Understanding"}
                </button>
              )}
            </div>
          )}
        </div>

        {/* Right (5 cols): Interactive Personal AI Tutor Chatbot */}
        <div className="flex flex-col rounded-2xl border border-indigo-500/30 bg-slate-900/95 p-5 shadow-lg xl:col-span-5">
          <div className="flex items-start justify-between gap-2 border-b border-slate-800 pb-3">
            <div>
              <h2 className="flex items-center gap-2 text-base font-bold text-slate-100">
                <GraduationCap className="h-5 w-5 text-blue-400" /> Personal AI Tutor
              </h2>
              <p className="mt-0.5 text-xs text-slate-400">
                Resolve doubts, get step-by-step explanations, or test yourself — grounded in your lesson.
              </p>
            </div>
            <span className="shrink-0 rounded-full border border-emerald-500/30 bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold text-emerald-300">
              Interactive
            </span>
          </div>

          {/* 1-Click Tutor Quick Actions */}
          <div className="mt-3 flex flex-wrap gap-1.5">
            <button
              type="button"
              disabled={sendingChat}
              onClick={() => handleSendChat("Explain this topic step by step", "tutor_explain")}
              className="inline-flex items-center gap-1 rounded-lg border border-blue-500/30 bg-blue-500/15 px-2.5 py-1.5 text-[11px] font-semibold text-blue-300 transition hover:bg-blue-600 hover:text-white disabled:opacity-50"
            >
              <BookOpen className="h-3.5 w-3.5" /> Step-by-Step Lesson
            </button>
            <button
              type="button"
              disabled={sendingChat}
              onClick={() => handleSendChat("Explain core mechanism with a beginner analogy", "analogy")}
              className="inline-flex items-center gap-1 rounded-lg border border-indigo-500/30 bg-indigo-500/15 px-2.5 py-1.5 text-[11px] font-semibold text-indigo-300 transition hover:bg-indigo-600 hover:text-white disabled:opacity-50"
            >
              <Lightbulb className="h-3.5 w-3.5" /> Analogy
            </button>
            <button
              type="button"
              onClick={() => setWorkspaceTab("quiz")}
              className="inline-flex items-center gap-1 rounded-lg border border-emerald-500/30 bg-emerald-500/15 px-2.5 py-1.5 text-[11px] font-semibold text-emerald-300 transition hover:bg-emerald-600 hover:text-white"
            >
              <ListChecks className="h-3.5 w-3.5" /> {quizQuestions.length || 4}-Q Micro-Quiz
            </button>
            <button
              type="button"
              disabled={sendingChat}
              onClick={() => handleSendChat("Explain the main ideas in simple everyday terms", "simplify")}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-[11px] font-semibold text-slate-200 transition hover:border-blue-500 hover:text-blue-300 disabled:opacity-50"
            >
              Simplify
            </button>
            {(episode.branch_options || []).slice(0, 1).map((b, i) => (
              <button
                key={i}
                type="button"
                disabled={sendingChat}
                onClick={() => handleSendChat(b, "branch")}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-[11px] font-medium text-slate-300 hover:border-blue-500 hover:text-blue-400 disabled:opacity-50"
              >
                <GitBranch className="h-3 w-3" /> {b}
              </button>
            ))}
          </div>

          <div className="my-3 min-h-[300px] max-h-[400px] flex-1 space-y-3 overflow-y-auto rounded-xl border border-slate-800 bg-slate-950/75 p-3.5">
            {chatHistory.length === 0 && (
              <div className="flex h-full flex-col items-center justify-center py-8 text-center">
                <GraduationCap className="mb-2 h-8 w-8 text-blue-400/70" />
                <p className="text-xs font-semibold text-slate-200">Hi! I'm your Personal AI Tutor for this lesson.</p>
                <p className="mt-1 max-w-xs text-[11px] text-slate-400">
                  Click <span className="text-blue-300 font-semibold">Step-by-Step Lesson</span>, try{" "}
                  <span className="text-emerald-300 font-semibold">Quiz Me</span>, or ask any doubt below!
                </p>
              </div>
            )}
            {chatHistory.map((m) => (
              <div
                key={m.id}
                className={`rounded-xl p-3 text-xs ${
                  m.role === "user"
                    ? "ml-8 bg-blue-600 text-white"
                    : "mr-3 border border-slate-800 bg-slate-900 text-slate-200"
                }`}
              >
                <div className={`mb-1 text-[10px] font-bold uppercase tracking-wider ${m.role === "user" ? "text-blue-100" : "text-blue-400"}`}>
                  {m.role === "user" ? "You" : "Personal Tutor"}
                </div>
                <p className="whitespace-pre-line leading-relaxed">{m.content}</p>
                {m.citations?.length > 0 && (
                  <div className="mt-2 border-t border-slate-800 pt-1.5 text-[10px] font-medium text-emerald-400">
                    Grounded in: {m.citations.map((c) => c.source_title).join(" · ")}
                  </div>
                )}
              </div>
            ))}
          </div>

          {quizActive && (
            <div className="mb-2.5 flex items-center gap-2 rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-2 text-xs">
              <span className="font-semibold text-emerald-300">Quick Quiz Reply:</span>
              {["A", "B", "C"].map((opt) => (
                <button
                  key={opt}
                  type="button"
                  disabled={sendingChat}
                  onClick={() => handleSendChat(opt, "qa")}
                  className="rounded-md border border-emerald-500/40 bg-slate-900 px-3 py-1 font-bold text-emerald-300 transition hover:bg-emerald-600 hover:text-white disabled:opacity-50"
                >
                  {opt}
                </button>
              ))}
            </div>
          )}

          <div className="space-y-2">
            <select
              value={chatMode}
              onChange={(e) => setChatMode(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200 focus:border-blue-500 focus:outline-none"
            >
              <option value="qa">Resolve My Doubt (Source-Grounded Q&A)</option>
              <option value="tutor_explain">Step-by-Step Tutor Explanation</option>
              <option value="simplify">Explain Like I'm New to This</option>
              <option value="analogy">Teach with an Everyday Analogy</option>
              <option value="quiz_me">Quiz Me to Check Understanding</option>
              <option value="opposing_view">Explore Counterpoint & Trade-offs</option>
              <option value="compare_previous">Compare with Previous Lesson</option>
              <option value="branch">Explore Sub-Topic Angle</option>
            </select>
            <div className="flex gap-2">
              <input
                value={chatInput}
                onChange={(e) => setChatInput(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && handleSendChat()}
                placeholder="Ask your tutor any doubt about this topic..."
                className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 placeholder:text-slate-500 focus:border-blue-500 focus:outline-none"
              />
              <button
                onClick={() => handleSendChat()}
                disabled={sendingChat}
                className="rounded-lg bg-blue-600 px-3.5 py-2 text-white hover:bg-blue-500 disabled:opacity-50"
              >
                <Send className="h-4 w-4" />
              </button>
            </div>
            <button
              onClick={() => handleFollowUp(chatInput.trim() || `Deep Dive Lesson: ${episode.topic}`)}
              className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg border border-blue-500/30 bg-blue-500/15 py-2 text-xs font-semibold text-blue-300 hover:bg-blue-600 hover:text-white"
            >
              <Sparkles className="h-3.5 w-3.5" /> Generate Deep-Dive Follow-Up Lesson
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
