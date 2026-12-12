import React, { useEffect, useState } from "react";
import { Database, Eye, Mic2, Sparkles, Trash2, Upload, X } from "lucide-react";
import { api } from "../api/client";
import { SourceDocument } from "../types";

interface Props {
  onGenerateFromSource: (sourceId: number, title: string, url?: string) => void;
}

export const IngestionPage: React.FC<Props> = ({ onGenerateFromSource }) => {
  const [sources, setSources] = useState<SourceDocument[]>([]);
  const [sourceType, setSourceType] = useState("url");
  const [originUrl, setOriginUrl] = useState("");
  const [title, setTitle] = useState("");
  const [rawText, setRawText] = useState("");
  const [statusMsg, setStatusMsg] = useState("");
  const [inspectSource, setInspectSource] = useState<SourceDocument | null>(null);
  const [passages, setPassages] = useState<any[]>([]);

  const reload = () => {
    api.listSources().then(setSources).catch(() => {});
  };

  useEffect(() => {
    reload();
  }, []);

  const handleIngest = async (e: React.FormEvent) => {
    e.preventDefault();
    setStatusMsg("Ingesting and scoring source credibility...");
    try {
      const res = await api.ingestSource({
        title: title || undefined,
        source_type: sourceType,
        origin_url: originUrl,
        raw_text: rawText,
      });
      setStatusMsg(
        res.duplicate_detected
          ? `Duplicate content detected via SHA-256 hash — linked existing source #${res.source.id}.`
          : `Ingested "${res.source.title}" (${res.passages_count} evidence passages).`
      );
      setOriginUrl("");
      setTitle("");
      setRawText("");
      reload();
    } catch (err: any) {
      setStatusMsg(`Error: ${err.message}`);
    }
  };

  const handlePdfUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setStatusMsg(`Uploading ${file.name}...`);
    try {
      const res = await api.uploadPdf(file);
      setStatusMsg(`PDF "${res.source.title}" indexed successfully.`);
      reload();
    } catch (err: any) {
      setStatusMsg(`PDF upload error: ${err.message}`);
    }
  };

  const handleInspect = async (s: SourceDocument) => {
    setInspectSource(s);
    const p = await api.getSourcePassages(s.id).catch(() => []);
    setPassages(p);
  };

  const handleDeleteSource = async (id: number) => {
    await api.deleteSource(id);
    if (inspectSource?.id === id) setInspectSource(null);
    reload();
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-bold text-slate-100">
          <Database className="h-6 w-6 text-blue-400" /> Study Materials & Sources
        </h1>
        <p className="text-sm text-slate-400">
          Upload PDFs, study notes, or lecture links so your Personal AI Tutor grounds every explanation in verified sources.
        </p>
      </div>

      {statusMsg && (
        <div className="rounded-lg border border-blue-500/30 bg-blue-500/10 p-3 text-sm text-blue-300">
          {statusMsg}
        </div>
      )}

      <form onSubmit={handleIngest} className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/90 p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-200">Ingest New Source</h2>
            <button
              type="button"
              onClick={() => {
                setSourceType("text");
                setTitle("Demo Study: Edge AI Inference & Quantization 2026");
                setOriginUrl("");
                setRawText(
                  "4-bit post-training quantization cut edge-device memory usage by 68% while retaining 97.4% benchmark accuracy. " +
                    "However, hardware audits noted a 12% accuracy drop on rare multilingual reasoning tasks unless mixed-precision calibration is applied."
                );
              }}
              className="inline-flex items-center gap-1 rounded-lg border border-blue-500/30 bg-blue-500/15 px-2.5 py-1 text-[11px] font-semibold text-blue-300 hover:bg-blue-600 hover:text-white"
            >
              <Sparkles className="h-3 w-3" /> Load Demo Text
            </button>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <select
              value={sourceType}
              onChange={(e) => setSourceType(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:border-blue-500 focus:outline-none"
            >
              <option value="url">Blog / Website URL</option>
              <option value="youtube">YouTube Transcript URL</option>
              <option value="text">Raw Text / Research Note</option>
            </select>
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Optional Title"
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 placeholder:text-slate-500 focus:border-blue-500 focus:outline-none"
            />
          </div>
          {sourceType !== "text" && (
            <input
              value={originUrl}
              onChange={(e) => setOriginUrl(e.target.value)}
              placeholder="https://..."
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 placeholder:text-slate-500 focus:border-blue-500 focus:outline-none"
            />
          )}
          <textarea
            rows={4}
            value={rawText}
            onChange={(e) => setRawText(e.target.value)}
            placeholder="Optional fallback text or full article content..."
            className="w-full rounded-lg border border-slate-700 bg-slate-950 p-3 text-sm text-slate-100 placeholder:text-slate-500 focus:border-blue-500 focus:outline-none"
          />
          <div className="flex flex-wrap items-center justify-between gap-3">
            <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-xs font-medium text-slate-200 hover:bg-slate-700">
              <Upload className="h-4 w-4 text-blue-400" /> Upload PDF / TXT
              <input type="file" accept=".pdf,.txt" onChange={handlePdfUpload} className="hidden" />
            </label>
            <button
              type="submit"
              className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-500"
            >
              Ingest & Chunk
            </button>
          </div>
        </form>

      {/* Source Credibility Table */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/90 shadow-sm">
        <div className="border-b border-slate-800 px-5 py-4">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-200">
            Research Intelligence & Source Credibility Ledger ({sources.length})
          </h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 bg-slate-950/70 text-xs font-semibold uppercase text-slate-400">
              <tr>
                <th className="px-5 py-3">Source Document</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Credibility</th>
                <th className="px-4 py-3">Published</th>
                <th className="px-5 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {sources.map((s) => (
                <tr key={s.id} className="hover:bg-slate-800/50">
                  <td className="px-5 py-3.5">
                    <div className="font-semibold text-slate-100">{s.title}</div>
                    <div className="max-w-xl truncate text-xs text-slate-400">{s.summary}</div>
                  </td>
                  <td className="px-4 py-3.5">
                    <span className="rounded bg-slate-800 px-2 py-0.5 text-xs font-medium uppercase text-slate-300">
                      {s.source_type}
                    </span>
                  </td>
                  <td className="px-4 py-3.5">
                    <span className="rounded-full border border-emerald-500/30 bg-emerald-500/15 px-2.5 py-0.5 text-xs font-semibold text-emerald-300">
                      {Math.round(s.reliability_score * 100)}%
                    </span>
                  </td>
                  <td className="px-4 py-3.5 text-xs text-slate-400">{s.published_at || "Verified"}</td>
                  <td className="px-5 py-3.5 text-right">
                    <div className="inline-flex items-center gap-1.5">
                      <button
                        onClick={() => handleInspect(s)}
                        className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs font-medium text-slate-200 hover:bg-slate-700"
                      >
                        <Eye className="h-3.5 w-3.5" /> Inspect
                      </button>
                      <button
                        onClick={() => onGenerateFromSource(s.id, s.title)}
                        className="inline-flex items-center gap-1 rounded border border-blue-500/30 bg-blue-500/15 px-2.5 py-1 text-xs font-semibold text-blue-300 hover:bg-blue-600 hover:text-white"
                      >
                        <Mic2 className="h-3.5 w-3.5" /> Podcast
                      </button>
                      <button
                        onClick={() => handleDeleteSource(s.id)}
                        className="rounded border border-slate-700 bg-slate-800 p-1.5 text-slate-400 hover:text-rose-400"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Passage Inspector Modal */}
      {inspectSource && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <div className="max-h-[85vh] w-full max-w-2xl overflow-y-auto rounded-xl border border-slate-800 bg-slate-900 p-6 shadow-2xl">
            <div className="mb-4 flex items-start justify-between border-b border-slate-800 pb-3">
              <div>
                <h3 className="text-base font-bold text-slate-100">{inspectSource.title}</h3>
                <p className="text-xs text-slate-400">
                  Author: {inspectSource.author} · Hash: {inspectSource.content_hash.slice(0, 14)}…
                </p>
              </div>
              <button onClick={() => setInspectSource(null)} className="text-slate-400 hover:text-slate-200">
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="space-y-3">
              <div className="text-xs font-semibold uppercase text-slate-400">
                Indexed Evidence Passages ({passages.length})
              </div>
              {passages.map((p) => (
                <div key={p.id} className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 text-xs">
                  <div className="mb-1 flex justify-between font-semibold text-blue-400">
                    <span>{p.section_label}</span>
                    <span>{p.page_or_timestamp}</span>
                  </div>
                  <p className="leading-relaxed text-slate-300">{p.text}</p>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
