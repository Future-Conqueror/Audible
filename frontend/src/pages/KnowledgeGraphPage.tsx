import React, { useEffect, useState } from "react";
import { BookOpen, Network, PlayCircle, RefreshCw, Search, Trash2 } from "lucide-react";
import { api } from "../api/client";
import { EpisodeSummary, KnowledgeEdge, KnowledgeNode } from "../types";

interface Props {
  episodes: EpisodeSummary[];
  selectedEpisodeId?: number;
  onSelectEpisode: (id: number) => void;
  onRefreshEpisodes: () => void;
}

export const KnowledgeGraphPage: React.FC<Props> = ({
  episodes,
  selectedEpisodeId,
  onSelectEpisode,
  onRefreshEpisodes,
}) => {
  const [nodes, setNodes] = useState<KnowledgeNode[]>([]);
  const [edges, setEdges] = useState<KnowledgeEdge[]>([]);
  const [query, setQuery] = useState("");
  const [epFilter, setEpFilter] = useState("");
  const [scope, setScope] = useState<"episode" | "all">(selectedEpisodeId ? "episode" : "all");
  const [rebuilding, setRebuilding] = useState(false);
  const [selectedNode, setSelectedNode] = useState<KnowledgeNode | null>(null);
  const [hoveredNodeId, setHoveredNodeId] = useState<number | null>(null);

  const activeEpisodeId = scope === "episode" && selectedEpisodeId ? selectedEpisodeId : null;

  const loadGraph = (q = query, epId = activeEpisodeId) => {
    api.getKnowledgeGraph(q, epId).then((res) => {
      setNodes(res.nodes || []);
      setEdges(res.edges || []);
      setSelectedNode(null);
    }).catch(() => {});
  };

  useEffect(() => {
    loadGraph(query, activeEpisodeId);
  }, [activeEpisodeId]);

  const handleRebuild = async () => {
    setRebuilding(true);
    try {
      await api.rebuildKnowledgeGraph(activeEpisodeId);
      loadGraph(query, activeEpisodeId);
    } finally {
      setRebuilding(false);
    }
  };

  const handleDeleteEpisode = async (id: number) => {
    await api.deleteEpisode(id);
    onRefreshEpisodes();
  };

  // Adaptive concentric layout covering all returned nodes cleanly without truncating links
  const cx = 380;
  const cy = 235;
  const visibleNodes = nodes.slice(0, 20);
  const positioned = visibleNodes.map((n, i, arr) => {
    if (i === 0) return { ...n, x: cx, y: cy };
    const innerCount = Math.min(5, arr.length - 1);
    if (i <= innerCount) {
      const angle = (2 * Math.PI * (i - 1)) / Math.max(1, innerCount) - Math.PI / 2;
      return { ...n, x: cx + 150 * Math.cos(angle), y: cy + 112 * Math.sin(angle) };
    }
    const outerTotal = Math.max(1, arr.length - 1 - innerCount);
    const angle = (2 * Math.PI * (i - 1 - innerCount)) / outerTotal - Math.PI / 2 + 0.28;
    return { ...n, x: cx + 285 * Math.cos(angle), y: cy + 182 * Math.sin(angle) };
  });
  const posMap = new Map(positioned.map((n) => [n.id, n]));
  const focusNodeId = hoveredNodeId ?? selectedNode?.id ?? null;

  const formatLabel = (raw: string) => (raw.length > 22 ? `${raw.slice(0, 20).trimEnd()}…` : raw);

  const filteredEpisodes = episodes.filter((e) =>
    `${e.title} ${e.topic} ${e.difficulty_level} ${e.language}`
      .toLowerCase()
      .includes(epFilter.toLowerCase())
  );

  return (
    <div className="space-y-6">
      <div className="grid gap-6 lg:grid-cols-12">
        {/* Interactive Knowledge Graph */}
        <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/90 p-5 shadow-sm lg:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="flex items-center gap-2 text-base font-bold text-slate-100">
                <Network className="h-5 w-5 text-blue-400" /> Concept Map Explorer
              </h2>
              <p className="text-[11px] text-slate-400">Click or hover any entity node to inspect relationships</p>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-0.5 text-[11px] font-semibold">
                <button
                  onClick={() => setScope("episode")}
                  className={`rounded-md px-2.5 py-1 ${
                    scope === "episode" ? "bg-slate-800 text-blue-400 shadow-sm" : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  This Episode
                </button>
                <button
                  onClick={() => setScope("all")}
                  className={`rounded-md px-2.5 py-1 ${
                    scope === "all" ? "bg-slate-800 text-blue-400 shadow-sm" : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  All Episodes
                </button>
              </div>
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && loadGraph(query, activeEpisodeId)}
                placeholder="Filter entities..."
                className="w-32 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 placeholder:text-slate-500 focus:border-blue-500 focus:outline-none"
              />
              <button
                onClick={() => loadGraph(query, activeEpisodeId)}
                className="rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-500"
              >
                Query
              </button>
              <button
                onClick={handleRebuild}
                disabled={rebuilding}
                title="Rebuild clean entities from episode sources"
                className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs font-semibold text-slate-200 hover:bg-slate-700 disabled:opacity-50"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${rebuilding ? "animate-spin" : ""}`} /> Rebuild
              </button>
            </div>
          </div>

          <svg viewBox="0 0 760 470" className="w-full rounded-lg border border-slate-800 bg-slate-950/90">
            {edges.map((edge) => {
              const s = posMap.get(edge.source_node_id);
              const t = posMap.get(edge.target_node_id);
              if (!s || !t) return null;
              const isHighlighted =
                focusNodeId !== null &&
                (edge.source_node_id === focusNodeId || edge.target_node_id === focusNodeId);
              const mx = s.x + (t.x - s.x) * 0.56;
              const my = s.y + (t.y - s.y) * 0.56;
              return (
                <g key={edge.id}>
                  <line
                    x1={s.x}
                    y1={s.y}
                    x2={t.x}
                    y2={t.y}
                    stroke={isHighlighted ? "#60a5fa" : "#334155"}
                    strokeWidth={isHighlighted ? "2.2" : "1.3"}
                    strokeOpacity={focusNodeId === null || isHighlighted ? 0.92 : 0.25}
                  />
                  {isHighlighted && (
                    <g transform={`translate(${mx}, ${my})`}>
                      <rect x="-34" y="-8.5" width="68" height="15" rx="7.5" fill="#1e293b" stroke="#3b82f6" strokeWidth="1" />
                      <text y="2.5" fill="#93c5fd" fontSize="8" fontWeight="600" textAnchor="middle">
                        {edge.relation.replace(/_/g, " ")}
                      </text>
                    </g>
                  )}
                </g>
              );
            })}
            {positioned.map((n) => {
              const active = selectedNode?.id === n.id;
              const palette: Record<string, string> = {
                topic: "#3b82f6",
                technology: "#06b6d4",
                claim: "#10b981",
                concept: "#6366f1",
              };
              const stroke = palette[n.node_type] || "#3b82f6";
              const shortText = formatLabel(n.label);
              const pillW = Math.max(76, Math.min(138, shortText.length * 6.2 + 16));
              return (
                <g
                  key={n.id}
                  transform={`translate(${n.x}, ${n.y})`}
                  onClick={() => setSelectedNode(n)}
                  onMouseEnter={() => setHoveredNodeId(n.id)}
                  onMouseLeave={() => setHoveredNodeId(null)}
                  className="cursor-pointer"
                >
                  <title>{n.label}</title>
                  {active && <circle r={22} fill="none" stroke={stroke} strokeOpacity="0.3" strokeWidth="6" />}
                  <circle
                    r={16}
                    fill={active ? stroke : "#0f172a"}
                    stroke={stroke}
                    strokeWidth="2.5"
                  />
                  <text
                    y={3.5}
                    fill={active ? "#ffffff" : stroke}
                    fontSize="9"
                    fontWeight="700"
                    textAnchor="middle"
                  >
                    {n.label.slice(0, 2).toUpperCase()}
                  </text>
                  <g transform="translate(0, 29)">
                    <rect
                      x={-pillW / 2}
                      y="-10"
                      width={pillW}
                      height="17"
                      rx="6"
                      fill="#0f172a"
                      fillOpacity="0.94"
                      stroke={active ? stroke : "#334155"}
                      strokeWidth="1"
                    />
                    <text y="2" fill="#f1f5f9" fontSize="9.5" textAnchor="middle" fontWeight="600">
                      {shortText}
                    </text>
                  </g>
                </g>
              );
            })}
          </svg>

          <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
            <div className="flex flex-wrap items-center gap-3">
              <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-blue-500" /> Topic</span>
              <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-cyan-500" /> Technology</span>
              <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-emerald-500" /> Verified Claim</span>
              <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-indigo-500" /> Concept</span>
            </div>
            <span>{nodes.length} entities · {edges.length} links</span>
          </div>

          {selectedNode && (
            <div className="rounded-lg border border-blue-500/30 bg-blue-500/10 p-3 text-xs text-slate-200">
              <div className="font-bold text-blue-300">
                {selectedNode.label} <span className="font-normal text-blue-400">({selectedNode.node_type})</span>
              </div>
              <div className="mt-0.5 text-slate-300">{selectedNode.description}</div>
              <div className="mt-1 text-[11px] text-slate-400">
                Weight: {selectedNode.weight} · Linked Episodes: {(selectedNode.episode_ids || []).join(", ") || "None"}
              </div>
            </div>
          )}
        </div>

        {/* Podcast Library */}
        <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/90 p-5 shadow-sm lg:col-span-5">
          <div className="flex items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 text-base font-bold text-slate-100">
              <BookOpen className="h-5 w-5 text-blue-400" /> Lesson Library ({filteredEpisodes.length})
            </h2>
            <div className="relative">
              <Search className="absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-500" />
              <input
                value={epFilter}
                onChange={(e) => setEpFilter(e.target.value)}
                placeholder="Search title, level, lang..."
                className="rounded-lg border border-slate-700 bg-slate-950 py-1.5 pl-8 pr-2.5 text-xs text-slate-100 placeholder:text-slate-500 focus:border-blue-500 focus:outline-none"
              />
            </div>
          </div>
          <div className="max-h-[450px] space-y-2.5 overflow-y-auto pr-1">
            {filteredEpisodes.map((ep) => (
              <div key={ep.id} className="rounded-lg border border-slate-800 bg-slate-950/70 p-3.5 transition hover:border-slate-700 hover:bg-slate-800/70">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="line-clamp-2 text-sm font-semibold text-slate-100">{ep.title}</div>
                    <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[10px] font-semibold">
                      <span className="rounded bg-emerald-500/15 px-1.5 py-0.5 uppercase text-emerald-300">
                        {ep.status}
                      </span>
                      <span className="rounded bg-slate-800 px-1.5 py-0.5 capitalize text-slate-300">
                        {ep.difficulty_level}
                      </span>
                      <span className="rounded bg-blue-500/15 px-1.5 py-0.5 text-blue-300">
                        {ep.language.toUpperCase()}
                      </span>
                      <span className="text-slate-400">{ep.claims_count} verified claims</span>
                    </div>
                  </div>
                  <div className="flex shrink-0 items-center gap-1.5">
                    <button
                      onClick={() => onSelectEpisode(ep.id)}
                      className="inline-flex items-center gap-1 rounded-lg border border-blue-500/30 bg-blue-500/15 px-2.5 py-1.5 text-xs font-semibold text-blue-300 hover:bg-blue-600 hover:text-white"
                    >
                      <PlayCircle className="h-3.5 w-3.5" /> Open
                    </button>
                    <button
                      onClick={() => handleDeleteEpisode(ep.id)}
                      className="rounded-lg border border-slate-700 bg-slate-800 p-1.5 text-slate-400 hover:text-rose-400"
                      title="Delete episode"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
