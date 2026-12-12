import React, { useEffect, useState } from "react";
import { Cpu, FileText, Globe, GraduationCap, Sparkles, Upload } from "lucide-react";
import { api } from "../api/client";
import { HostProfile, SourceDocument } from "../types";

interface Props {
  initialTopic?: string;
  initialUrl?: string;
  initialSourceIds?: number[];
  onJobStarted: (jobId: string, episodeId: number) => void;
}

export const GeneratorPage: React.FC<Props> = ({
  initialTopic = "",
  initialUrl = "",
  initialSourceIds = [],
  onJobStarted,
}) => {
  const [title, setTitle] = useState("");
  const [topic, setTopic] = useState(initialTopic);
  const [urlsText, setUrlsText] = useState(initialUrl);
  const [rawText, setRawText] = useState("");
  const [duration, setDuration] = useState(10);
  const [difficulty, setDifficulty] = useState("intermediate");
  const [language, setLanguage] = useState("en");
  const [requireApproval, setRequireApproval] = useState(false);
  const [sources, setSources] = useState<SourceDocument[]>([]);
  const [selectedSourceIds, setSelectedSourceIds] = useState<number[]>(initialSourceIds);
  const [hosts, setHosts] = useState<HostProfile[]>([]);
  const [hostAId, setHostAId] = useState<number | undefined>();
  const [hostBId, setHostBId] = useState<number | undefined>();
  const [submitting, setSubmitting] = useState(false);
  const [uploadStatus, setUploadStatus] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (initialTopic) setTopic(initialTopic);
  }, [initialTopic]);

  useEffect(() => {
    if (initialUrl) setUrlsText(initialUrl);
  }, [initialUrl]);

  useEffect(() => {
    if (initialSourceIds.length > 0) setSelectedSourceIds(initialSourceIds);
  }, [initialSourceIds]);

  const loadMeta = () => {
    api.listSources().then(setSources).catch(() => {});
    api.listHosts().then((h) => {
      setHosts(h);
      if (h.length >= 2) {
        setHostAId((prev) => prev || h[0].id);
        setHostBId((prev) => prev || h[1].id);
      }
    }).catch(() => {});
  };

  useEffect(() => {
    loadMeta();
  }, []);

  const toggleSource = (id: number) => {
    setSelectedSourceIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );
  };

  const handleDirectPdf = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadStatus(`Indexing ${file.name}...`);
    try {
      const res = await api.uploadPdf(file);
      setSelectedSourceIds((prev) =>
        prev.includes(res.source.id) ? prev : [...prev, res.source.id]
      );
      setUploadStatus(`Attached "${res.source.title}"`);
      if (!topic.trim()) setTopic(res.source.title);
      loadMeta();
    } catch (err: any) {
      setUploadStatus(`Upload failed: ${err.message}`);
    }
  };

  const loadDemoScenario = () => {
    setTopic("Autonomous AI Agents in Software Engineering: Speed vs Code Reliability");
    setTitle("Demo Lesson: Autonomous Coding Agents in Production");
    setUrlsText("https://en.wikipedia.org/wiki/Software_engineering");
    setRawText(
      "Multi-agent coding assistants reduced pull-request turnaround time by 42% across 850 enterprise repositories in 2026. " +
        "When an automated verification agent ran unit tests and static analysis before proposing diffs, production regression bugs fell from 14% to 3.8%.\n\n" +
        "However, senior engineering leads reported critical trade-offs. Running multi-agent verification added 2.4x compute latency, " +
        "and overly strict test gates rejected 9% of valid refactoring patches as false negatives. Teams mitigate this by running fast deterministic lint checks before invoking LLMs."
    );
    setDuration(5);
    setDifficulty("intermediate");
    setLanguage("en");
    setSelectedSourceIds([]);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const urls = urlsText
        .split("\n")
        .map((u) => u.trim())
        .filter(Boolean);
      const res = await api.generateEpisode({
        title: title || undefined,
        topic: topic || "Autonomous Multi-Source Knowledge Synthesis",
        source_ids: selectedSourceIds,
        urls,
        raw_text: rawText,
        duration_target_min: duration,
        difficulty_level: difficulty,
        language,
        format_mode: "educational",
        conversation_intensity: "balanced",
        host_a_id: hostAId,
        host_b_id: hostBId,
        require_approval: requireApproval,
        generate_video_assets: true,
      });
      onJobStarted(res.job_id, res.episode_id);
    } catch (err: any) {
      setError(err.message || "Failed to launch workflow");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-bold text-slate-100">
            <GraduationCap className="h-5 w-5 text-blue-400" /> Personal Tutor Lesson Builder
          </h1>
          <p className="text-xs text-slate-400">
            Turn any topic, textbook excerpt, article, or PDF into an interactive audio lesson with a Personal AI Tutor.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={loadDemoScenario}
            className="inline-flex items-center gap-1.5 rounded-lg border border-blue-500/30 bg-blue-500/15 px-3 py-1.5 text-xs font-semibold text-blue-300 transition hover:bg-blue-600 hover:text-white"
          >
            <Sparkles className="h-3.5 w-3.5" /> Load Demo Lesson
          </button>
          <span className="rounded-full border border-slate-700 bg-slate-800 px-3 py-1 text-xs font-semibold text-slate-300">
            15-Agent Tutor Engine
          </span>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-sm text-rose-300">
          {error}
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/90 p-6 shadow-sm">
        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-400">
              Topic or Study Question *
            </label>
            <input
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              placeholder="e.g., How Quantum Error Correction Works"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 placeholder:text-slate-500 focus:border-blue-500 focus:outline-none"
              required
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-400">
              Lesson Title (Optional)
            </label>
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Auto-generated if blank"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 placeholder:text-slate-500 focus:border-blue-500 focus:outline-none"
            />
          </div>
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <label className="mb-1 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-400">
              <Globe className="h-3.5 w-3.5 text-blue-400" /> URLs / YouTube Links
            </label>
            <textarea
              rows={3}
              value={urlsText}
              onChange={(e) => setUrlsText(e.target.value)}
              placeholder="https://arxiv.org/abs/2501.00412 (one URL per line)"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 p-3 text-sm text-slate-100 placeholder:text-slate-500 focus:border-blue-500 focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-400">
              <FileText className="h-3.5 w-3.5 text-blue-400" /> Paste Source Excerpt
            </label>
            <textarea
              rows={3}
              value={rawText}
              onChange={(e) => setRawText(e.target.value)}
              placeholder="Paste study text, findings, or notes..."
              className="w-full rounded-lg border border-slate-700 bg-slate-950 p-3 text-sm text-slate-100 placeholder:text-slate-500 focus:border-blue-500 focus:outline-none"
            />
          </div>
        </div>

        {/* Visual Interactive Segmented Controls */}
        <div className="grid gap-4 sm:grid-cols-3">
          <div>
            <div className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-slate-400">Duration</div>
            <div className="grid grid-cols-4 gap-1.5 rounded-lg bg-slate-950 p-1 text-xs font-semibold">
              {[5, 10, 20, 30].map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => setDuration(m)}
                  className={`rounded-md py-1.5 transition ${
                    duration === m ? "bg-slate-800 text-blue-400 shadow-sm ring-1 ring-blue-500/30" : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  {m}m
                </button>
              ))}
            </div>
          </div>

          <div>
            <div className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-slate-400">Level</div>
            <div className="grid grid-cols-3 gap-1.5 rounded-lg bg-slate-950 p-1 text-xs font-semibold">
              {[
                ["beginner", "Beginner"],
                ["intermediate", "Intermediate"],
                ["expert", "Expert"],
              ].map(([val, lbl]) => (
                <button
                  key={val}
                  type="button"
                  onClick={() => setDifficulty(val)}
                  className={`rounded-md py-1.5 transition ${
                    difficulty === val ? "bg-slate-800 text-blue-400 shadow-sm ring-1 ring-blue-500/30" : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  {lbl}
                </button>
              ))}
            </div>
          </div>

          <div>
            <div className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-slate-400">Language</div>
            <div className="grid grid-cols-3 gap-1.5 rounded-lg bg-slate-950 p-1 text-xs font-semibold">
              {[
                ["en", "EN"],
                ["hi", "Hindi"],
                ["gu", "Gujarati"],
              ].map(([val, lbl]) => (
                <button
                  key={val}
                  type="button"
                  onClick={() => setLanguage(val)}
                  className={`rounded-md py-1.5 transition ${
                    language === val ? "bg-slate-800 text-blue-400 shadow-sm ring-1 ring-blue-500/30" : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  {lbl}
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Attach Knowledge Base / PDF */}
        <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5">
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-semibold uppercase tracking-wide text-slate-300">
              Attach Sources ({selectedSourceIds.length} selected · empty = live research)
            </span>
            <div className="flex items-center gap-2">
              <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700">
                <Upload className="h-3.5 w-3.5 text-blue-400" /> Upload PDF
                <input type="file" accept=".pdf,.txt" onChange={handleDirectPdf} className="hidden" />
              </label>
              {selectedSourceIds.length > 0 && (
                <button type="button" onClick={() => setSelectedSourceIds([])} className="text-xs font-semibold text-blue-400 hover:underline">
                  Clear
                </button>
              )}
            </div>
          </div>
          {uploadStatus && <div className="mb-2 text-xs font-medium text-blue-400">{uploadStatus}</div>}
          <div className="grid max-h-28 gap-2 overflow-y-auto pr-1 sm:grid-cols-2">
            {sources.map((s) => (
              <label
                key={s.id}
                className={`flex cursor-pointer items-center gap-2 rounded-lg border p-2 text-xs ${
                  selectedSourceIds.includes(s.id)
                    ? "border-blue-500/60 bg-blue-500/15 text-slate-100"
                    : "border-slate-800 bg-slate-900 text-slate-300 hover:border-slate-700"
                }`}
              >
                <input
                  type="checkbox"
                  checked={selectedSourceIds.includes(s.id)}
                  onChange={() => toggleSource(s.id)}
                  className="accent-blue-500"
                />
                <span className="truncate font-medium">{s.title}</span>
                <span className="ml-auto shrink-0 rounded bg-emerald-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-300">
                  {Math.round(s.reliability_score * 100)}%
                </span>
              </label>
            ))}
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-400">Host A</label>
            <select
              value={hostAId || ""}
              onChange={(e) => setHostAId(Number(e.target.value))}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:border-blue-500 focus:outline-none"
            >
              {hosts.map((h) => (
                <option key={h.id} value={h.id}>{h.name} ({h.role_type})</option>
              ))}
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-400">Host B</label>
            <select
              value={hostBId || ""}
              onChange={(e) => setHostBId(Number(e.target.value))}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:border-blue-500 focus:outline-none"
            >
              {hosts.map((h) => (
                <option key={h.id} value={h.id}>{h.name} ({h.role_type})</option>
              ))}
            </select>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-800 pt-4">
          <label className="flex items-center gap-2 text-xs font-medium text-slate-300">
            <input
              type="checkbox"
              checked={requireApproval}
              onChange={(e) => setRequireApproval(e.target.checked)}
              className="accent-blue-500"
            />
            Require Human Approval before Audio
          </label>
          <button
            type="submit"
            disabled={submitting}
            className="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-6 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-blue-500 disabled:opacity-50"
          >
            <Cpu className="h-4 w-4" />
            {submitting ? "Preparing Lesson..." : "Generate Tutor Lesson"}
          </button>
        </div>
      </form>
    </div>
  );
};
