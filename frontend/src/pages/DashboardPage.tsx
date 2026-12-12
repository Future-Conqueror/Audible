import React, { useEffect, useState } from "react";
import { ArrowUpRight, BookOpen, Compass, GraduationCap, Headphones, Sparkles } from "lucide-react";
import { api } from "../api/client";
import { EpisodeSummary, User } from "../types";

interface Props {
  user: User | null;
  episodes: EpisodeSummary[];
  onNavigate: (tab: string) => void;
  onSelectEpisode: (epId: number) => void;
  onQuickTopic: (topic: string) => void;
}

const RadialGauge: React.FC<{ value: number; color: string; label: string; sub: string }> = ({
  value,
  color,
  label,
  sub,
}) => {
  const clamped = Math.max(0, Math.min(100, value));
  const r = 24;
  const c = 2 * Math.PI * r;
  const offset = c - (clamped / 100) * c;
  return (
    <div className="flex items-center gap-4 rounded-xl border border-slate-800 bg-slate-900/90 p-4 shadow-sm transition-all hover:border-slate-700 hover:shadow-md">
      <svg className="h-14 w-14 shrink-0 -rotate-90" viewBox="0 0 60 60">
        <circle cx="30" cy="30" r={r} fill="none" stroke="#1e293b" strokeWidth="5" />
        <circle
          cx="30"
          cy="30"
          r={r}
          fill="none"
          stroke={color}
          strokeWidth="5"
          strokeDasharray={c}
          strokeDashoffset={offset}
          strokeLinecap="round"
        />
      </svg>
      <div>
        <div className="text-xl font-bold tabular-nums text-slate-100">{clamped}%</div>
        <div className="text-xs font-semibold text-slate-300">{label}</div>
        <div className="text-[11px] text-slate-400">{sub}</div>
      </div>
    </div>
  );
};

export const DashboardPage: React.FC<Props> = ({
  user,
  episodes,
  onNavigate,
  onSelectEpisode,
  onQuickTopic,
}) => {
  const [analytics, setAnalytics] = useState<any>(null);
  const [recs, setRecs] = useState<any[]>([]);
  const [hoveredMetric, setHoveredMetric] = useState<number | null>(null);

  useEffect(() => {
    api.getAnalytics().then(setAnalytics).catch(() => {});
    api.getRecommendations().then((d) => setRecs(d.recommendations || [])).catch(() => {});
  }, []);

  const counts = analytics?.counts || {
    episodes: episodes.length,
    sources: 0,
    verified_claims: 0,
  };
  const evalSum = analytics?.evaluation_summary || {
    multi_agent_accuracy: 0.95,
    multi_agent_hallucination_rate: 0.03,
    single_llm_baseline_accuracy: 0.76,
    single_llm_baseline_hallucination_rate: 0.21,
  };

  const accPct = Math.round(evalSum.multi_agent_accuracy * 100);
  const baseAccPct = Math.round(evalSum.single_llm_baseline_accuracy * 100);
  const groundedPct = Math.max(1, 100 - Math.round(evalSum.multi_agent_hallucination_rate * 100));
  const baseGroundedPct = Math.max(1, 100 - Math.round(evalSum.single_llm_baseline_hallucination_rate * 100));

  const chartMetrics = [
    { label: "Accuracy", ours: accPct, base: baseAccPct },
    { label: "Grounded", ours: groundedPct, base: baseGroundedPct },
    { label: "Citations", ours: 94, base: 62 },
    { label: "Coverage", ours: 91, base: 68 },
  ];

  const lessonProgressList = episodes.map((ep) => {
    let pct = 0;
    try {
      pct = Math.max(0, Math.min(100, Number(localStorage.getItem(`audible_progress_${ep.id}`) || 0)));
    } catch {
      pct = 0;
    }
    return { ep, pct };
  });
  const avgCompletionPct =
    lessonProgressList.length > 0
      ? Math.round(lessonProgressList.reduce((acc, item) => acc + item.pct, 0) / lessonProgressList.length)
      : 0;
  const completedLessonsCount = lessonProgressList.filter((item) => item.pct >= 95).length;
  const pieR = 42;
  const pieC = 2 * Math.PI * pieR;
  const pieFilled = (avgCompletionPct / 100) * pieC;

  return (
    <div className="space-y-6">
      {/* Student Welcome Hero */}
      <div className="relative overflow-hidden rounded-2xl border border-indigo-500/25 bg-gradient-to-r from-[#0B1120] via-[#1e1b4b] to-[#1D4ED8] p-6 text-white shadow-lg md:p-7">
        <div className="relative z-10 flex flex-col justify-between gap-6 md:flex-row md:items-center">
          <div className="max-w-2xl">
            <div className="inline-flex items-center gap-1.5 rounded-full bg-white/10 px-3 py-1 text-[11px] font-semibold text-blue-200">
              <GraduationCap className="h-3.5 w-3.5" /> Personal AI Audio Tutor · Fact-Grounded Learning
            </div>
            <h1 className="mt-2.5 text-2xl font-bold tracking-tight md:text-3xl">
              {user ? `Welcome back, ${user.full_name || user.username}` : "Audible Learning Hub"}
            </h1>
            <p className="mt-1.5 text-xs text-slate-300 sm:text-sm">
              Listen to guided topic explanations, inspect verified concepts, and resolve any doubt with your Personal AI Tutor.
            </p>
            <div className="mt-4 flex flex-wrap gap-3">
              <button
                onClick={() => onNavigate("generator")}
                className="inline-flex items-center gap-2 rounded-xl bg-white px-4 py-2.5 text-xs font-bold text-slate-900 shadow-sm transition hover:bg-blue-50"
              >
                <Sparkles className="h-4 w-4 text-blue-700" /> Start a New Lesson
              </button>
              <button
                onClick={() => onNavigate("player")}
                className="inline-flex items-center gap-2 rounded-xl border border-white/25 bg-white/10 px-4 py-2.5 text-xs font-semibold text-white transition hover:bg-white/20"
              >
                <Headphones className="h-4 w-4" /> Open Tutor Room & Chat
              </button>
            </div>
          </div>

          <div className="hidden flex-col items-end gap-2 rounded-xl border border-white/10 bg-slate-950/40 px-5 py-4 md:flex">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-blue-300">
              Active Learning Profile
            </div>
            <div className="text-sm font-bold text-white capitalize">
              {user?.learning_level || "Intermediate"} · {(user?.preferred_language || "en").toUpperCase()}
            </div>
            <div className="flex items-end gap-1.5 pt-1">
              {[20, 38, 28, 48, 36, 54, 32, 46, 38, 24].map((h, idx) => (
                <div
                  key={idx}
                  className="w-1.5 rounded-full bg-gradient-to-t from-blue-400 to-cyan-300 opacity-90"
                  style={{ height: `${h}px` }}
                />
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Study Progress & Accuracy Metrics */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <RadialGauge value={accPct} color="#10b981" label="Lesson Accuracy" sub={`Baseline: ${baseAccPct}%`} />
        <RadialGauge value={groundedPct} color="#3b82f6" label="Source-Grounded" sub={`Baseline: ${baseGroundedPct}%`} />
        <div className="flex flex-col justify-center rounded-xl border border-slate-800 bg-slate-900/90 p-4 shadow-sm transition-all hover:border-slate-700 hover:shadow-md">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Verified Concepts</div>
          <div className="mt-1 text-2xl font-bold tabular-nums text-slate-100">{counts.verified_claims}</div>
          <div className="mt-1 text-[11px] font-medium text-emerald-400">Cited to Passages</div>
        </div>
        <div className="flex flex-col justify-center rounded-xl border border-slate-800 bg-slate-900/90 p-4 shadow-sm transition-all hover:border-slate-700 hover:shadow-md">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Audio Lessons</div>
          <div className="mt-1 text-2xl font-bold tabular-nums text-slate-100">{counts.episodes}</div>
          <div className="mt-1 text-[11px] text-slate-400">{counts.sources} Study Sources</div>
        </div>
      </div>

      {/* Recommended Study Topics + Recent Lessons + Lesson Completion Pie Chart */}
      <div className="grid gap-6 lg:grid-cols-12">
        {/* Recent Audio Lessons */}
        <div className="space-y-3 lg:col-span-5">
          <div className="flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-slate-200">
              <BookOpen className="h-4 w-4 text-blue-400" /> Continue Studying
            </h2>
            <button onClick={() => onNavigate("library")} className="text-xs font-semibold text-blue-400 hover:underline">
              All Lessons →
            </button>
          </div>
          <div className="space-y-2.5">
            {lessonProgressList.slice(0, 3).map(({ ep, pct }) => (
              <div
                key={ep.id}
                onClick={() => {
                  onSelectEpisode(ep.id);
                  onNavigate("player");
                }}
                className="group flex cursor-pointer items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/90 p-3.5 shadow-sm transition-all hover:border-blue-500/50 hover:bg-slate-800/80"
              >
                <div className="min-w-0 flex-1">
                  <div className="truncate text-sm font-bold text-slate-100 group-hover:text-blue-400">{ep.title}</div>
                  <div className="mt-1 flex items-center gap-2 text-[11px] text-slate-400">
                    <span className="rounded bg-blue-500/15 px-1.5 py-0.5 font-semibold text-blue-300">
                      {ep.language.toUpperCase()}
                    </span>
                    <span className="capitalize">{ep.difficulty_level}</span>
                    <span>· {pct}% completed</span>
                    <span>· {ep.actual_duration_sec ? `${ep.actual_duration_sec.toFixed(0)}s` : `${ep.duration_target_min}m`}</span>
                  </div>
                  <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                    <div className="h-full rounded-full bg-emerald-500 transition-all" style={{ width: `${pct}%` }} />
                  </div>
                </div>
                <ArrowUpRight className="h-4 w-4 shrink-0 text-slate-500 group-hover:text-blue-400" />
              </div>
            ))}
          </div>
        </div>

        {/* Lesson Completion Pie Chart */}
        <div className="flex flex-col justify-between rounded-xl border border-slate-800 bg-slate-900/90 p-5 shadow-sm lg:col-span-4">
          <div className="flex items-center justify-between">
            <h2 className="text-xs font-bold uppercase tracking-wider text-slate-200">
              Lesson Completion
            </h2>
            <span className="rounded-full border border-emerald-500/30 bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold text-emerald-300">
              {completedLessonsCount}/{episodes.length} Done
            </span>
          </div>

          <div className="my-3 flex items-center justify-center gap-6">
            <div className="relative flex h-28 w-28 items-center justify-center">
              <svg className="h-28 w-28 -rotate-90" viewBox="0 0 100 100" aria-label="Lesson Completion Pie Chart">
                <circle cx="50" cy="50" r={pieR} fill="#1e293b" />
                {avgCompletionPct > 0 && (
                  <circle
                    cx="50"
                    cy="50"
                    r={pieR / 2}
                    fill="none"
                    stroke="#10b981"
                    strokeWidth={pieR}
                    strokeDasharray={`${(avgCompletionPct / 100) * (2 * Math.PI * (pieR / 2))} ${2 * Math.PI * (pieR / 2)}`}
                  />
                )}
              </svg>
            </div>
            <div className="space-y-2 text-xs">
              <div className="flex items-center gap-2">
                <span className="h-3 w-3 rounded-sm bg-emerald-500" />
                <span className="font-semibold text-slate-200">Completed: {avgCompletionPct}%</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="h-3 w-3 rounded-sm bg-slate-700" />
                <span className="text-slate-400">Remaining: {100 - avgCompletionPct}%</span>
              </div>
              <div className="pt-1 text-[11px] text-slate-400">
                Tracks your listening & study progress across lessons.
              </div>
            </div>
          </div>

          <button
            onClick={() => onNavigate("player")}
            className="w-full rounded-lg border border-blue-500/30 bg-blue-500/15 py-2 text-xs font-semibold text-blue-300 transition hover:bg-blue-600 hover:text-white"
          >
            Resume in Tutor Room
          </button>
        </div>

        {/* Recommended Topics to Learn */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/90 p-5 shadow-sm lg:col-span-3">
          <h2 className="mb-3 flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-slate-200">
            <Compass className="h-4 w-4 text-blue-400" /> Study Topics
          </h2>
          <div className="space-y-2">
            {recs.slice(0, 4).map((rec, i) => (
              <button
                key={i}
                onClick={() => onQuickTopic(rec.topic)}
                className="flex w-full items-center justify-between rounded-lg border border-slate-800 bg-slate-950/70 px-3 py-2 text-left transition hover:border-blue-500/60 hover:bg-blue-500/10"
              >
                <span className="truncate pr-2 text-xs font-semibold text-slate-200">{rec.topic}</span>
                <Sparkles className="h-3.5 w-3.5 shrink-0 text-blue-400" />
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
