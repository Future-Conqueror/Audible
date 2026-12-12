import React, { useEffect, useState } from "react";
import { CheckCircle2, Clock, Cpu, Play, RefreshCw, ShieldCheck } from "lucide-react";
import { api, createWorkflowSocket } from "../api/client";
import { AgentLog, WorkflowRun } from "../types";

const ALL_15_AGENTS = [
  "SupervisorAgent",
  "TrendDiscoveryAgent",
  "ResearchAgent",
  "SourceReliabilityAgent",
  "RAGAgent",
  "ContradictionDetectionAgent",
  "FactVerificationAgent",
  "KnowledgeGraphAgent",
  "AudiencePersonalizationAgent",
  "ScriptwritingAgent",
  "DebateAgent",
  "HostAAgent",
  "HostBAgent",
  "AudioProductionAgent",
  "QualityEvaluationAgent",
];

interface Props {
  activeJobId: string | null;
  onOpenEpisode: (epId: number) => void;
}

export const WorkflowMonitorPage: React.FC<Props> = ({ activeJobId, onOpenEpisode }) => {
  const [runs, setRuns] = useState<WorkflowRun[]>([]);
  const [selectedJob, setSelectedJob] = useState<string>(activeJobId || "");
  const [runDetail, setRunDetail] = useState<WorkflowRun | null>(null);
  const [logs, setLogs] = useState<AgentLog[]>([]);

  const loadRuns = () => {
    api.listWorkflows().then((list) => {
      setRuns(list);
      if (!selectedJob && list.length > 0) {
        setSelectedJob(list[0].job_id);
      }
    }).catch(() => {});
  };

  const loadJobDetail = (jobId: string) => {
    if (!jobId) return;
    api.getWorkflow(jobId).then((res) => {
      setRunDetail(res.run);
      setLogs(res.logs || []);
    }).catch(() => {});
  };

  useEffect(() => {
    if (activeJobId) setSelectedJob(activeJobId);
  }, [activeJobId]);

  useEffect(() => {
    loadRuns();
  }, []);

  useEffect(() => {
    if (!selectedJob) return;
    loadJobDetail(selectedJob);
    const ws = createWorkflowSocket(selectedJob, () => {
      loadJobDetail(selectedJob);
    });
    const timer = setInterval(() => {
      if (runDetail && (runDetail.status === "completed" || runDetail.status === "failed")) {
        return;
      }
      loadJobDetail(selectedJob);
    }, 2500);
    return () => {
      clearInterval(timer);
      ws?.close();
    };
  }, [selectedJob, runDetail?.status]);

  const handleApprove = async () => {
    if (!selectedJob) return;
    await api.approveWorkflow(selectedJob);
    loadJobDetail(selectedJob);
  };

  const logByAgent = new Map(logs.map((l) => [l.agent_name, l]));
  const completedAgents = new Set(logs.map((l) => l.agent_name));
  const totalDurationMs = logs.reduce((acc, l) => acc + (l.duration_ms || 0), 0);
  const pct = runDetail?.progress_pct ?? 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold text-slate-100">
            <Cpu className="h-6 w-6 text-blue-400" /> Lesson Generation Pipeline
          </h1>
          <p className="text-sm text-slate-400">Live 15-node LangGraph research, verification, and audio tutor synthesis</p>
        </div>
        <div className="flex items-center gap-2">
          <select
            value={selectedJob}
            onChange={(e) => setSelectedJob(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs font-medium text-slate-200 shadow-sm focus:border-blue-500 focus:outline-none"
          >
            {runs.map((r) => (
              <option key={r.job_id} value={r.job_id}>
                Job {r.job_id} ({r.status} · {r.progress_pct}%)
              </option>
            ))}
          </select>
          <button
            onClick={() => loadJobDetail(selectedJob)}
            className="rounded-lg border border-slate-700 bg-slate-900 p-2 text-slate-300 shadow-sm hover:bg-slate-800"
          >
            <RefreshCw className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* Visual 3-Stage Stepper + Active Run Banner */}
      {runDetail && (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/90 p-6 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="flex items-center gap-2">
                <span className="rounded-full bg-blue-500/15 px-2.5 py-0.5 text-[11px] font-bold uppercase text-blue-300">
                  {runDetail.status}
                </span>
                <span className="font-mono text-xs text-slate-400">{runDetail.job_id}</span>
              </div>
              <div className="mt-1.5 text-lg font-bold text-slate-100">{runDetail.current_agent}</div>
              <div className="mt-1 flex flex-wrap items-center gap-2 text-xs tabular-nums text-slate-400">
                <span>
                  {runDetail.total_tokens > 0
                    ? `${runDetail.total_tokens.toLocaleString()} tokens · $${runDetail.estimated_cost_usd.toFixed(5)}`
                    : "Local Hybrid Engine · $0.00 API Cost"}
                </span>
                <span>·</span>
                <span>{completedAgents.size}/15 Agents Complete</span>
                {totalDurationMs > 0 && (
                  <>
                    <span>·</span>
                    <span>{(totalDurationMs / 1000).toFixed(2)}s pipeline latency</span>
                  </>
                )}
              </div>
            </div>
            <div className="flex items-center gap-2">
              {runDetail.status === "awaiting_approval" && (
                <button
                  onClick={handleApprove}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2.5 text-xs font-semibold text-white shadow-sm hover:bg-emerald-500"
                >
                  <ShieldCheck className="h-4 w-4" /> Approve & Render Audio
                </button>
              )}
              {runDetail.status === "completed" && runDetail.episode_id && (
                <button
                  onClick={() => onOpenEpisode(runDetail.episode_id!)}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-blue-600 px-4 py-2.5 text-xs font-semibold text-white shadow-sm hover:bg-blue-500"
                >
                  <Play className="h-4 w-4" /> Open in Player
                </button>
              )}
            </div>
          </div>

          <div className="mt-5 grid grid-cols-3 gap-3 text-xs font-semibold">
            {[
              { label: "1. Research & RAG", threshold: 34 },
              { label: "2. Verify & Debate", threshold: 75 },
              { label: "3. Audio & Quality", threshold: 100 },
            ].map((stage) => (
              <div
                key={stage.label}
                className={`rounded-lg border px-3 py-2 ${
                  pct >= stage.threshold
                    ? "border-emerald-500/30 bg-emerald-500/15 text-emerald-300"
                    : "border-slate-800 bg-slate-950/70 text-slate-500"
                }`}
              >
                {stage.label}
              </div>
            ))}
          </div>

          <div className="mt-3 h-2 w-full overflow-hidden rounded-full bg-slate-800">
            <div
              className="h-full bg-gradient-to-r from-blue-500 to-indigo-500 transition-all duration-300"
              style={{ width: `${pct}%` }}
            />
          </div>
        </div>
      )}

      {/* 15-Agent Compact Matrix */}
      <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {ALL_15_AGENTS.map((agent, idx) => {
          const logEntry = logByAgent.get(agent);
          const done = completedAgents.has(agent);
          const isCurrent = runDetail?.current_agent === agent && runDetail?.status === "running";
          return (
            <div
              key={agent}
              className={`rounded-xl border p-3.5 text-xs transition-all ${
                done
                  ? "border-emerald-500/30 bg-slate-900/90 shadow-sm"
                  : isCurrent
                  ? "border-blue-500 bg-blue-500/15 shadow-sm"
                  : "border-slate-800 bg-slate-950/60 text-slate-500"
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="font-mono text-[10px] font-bold text-slate-500">#{idx + 1}</span>
                {done ? (
                  <div className="flex items-center gap-1.5">
                    {logEntry && (
                      <span className="font-mono text-[10px] tabular-nums text-slate-400">
                        {logEntry.duration_ms}ms
                      </span>
                    )}
                    <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                  </div>
                ) : (
                  <Clock className="h-4 w-4 opacity-50" />
                )}
              </div>
              <div className="mt-1.5 font-semibold text-slate-100">{agent.replace("Agent", "")}</div>
            </div>
          );
        })}
      </div>

      {/* Compact Execution Table */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/90 shadow-sm">
        <div className="border-b border-slate-800 px-5 py-3 text-xs font-bold uppercase tracking-wider text-slate-300">
          Execution Trace
        </div>
        <div className="divide-y divide-slate-800">
          {logs.map((log) => (
            <div key={log.id} className="flex items-center justify-between gap-4 px-5 py-2.5 text-xs">
              <div className="min-w-0">
                <span className="font-semibold text-blue-400">{log.agent_name}</span>
                <span className="ml-2 text-slate-300">{log.summary}</span>
              </div>
              <span className="shrink-0 font-mono text-[11px] tabular-nums text-slate-400">
                {log.duration_ms}ms
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
