import React, { useEffect, useState } from "react";
import {
  BarChart3,
  BookOpen,
  Cpu,
  Database,
  GraduationCap,
  Headphones,
  LogIn,
  LogOut,
  Menu,
  Network,
  Sliders,
  Sparkles,
  UserCog,
  X,
} from "lucide-react";
import { api, getToken, setToken } from "./api/client";
import { AuthModal } from "./components/AuthModal";
import { ProfileModal } from "./components/ProfileModal";
import { AnalyticsAdminPage } from "./pages/AnalyticsAdminPage";
import { DashboardPage } from "./pages/DashboardPage";
import { GeneratorPage } from "./pages/GeneratorPage";
import { IngestionPage } from "./pages/IngestionPage";
import { KnowledgeGraphPage } from "./pages/KnowledgeGraphPage";
import { PlayerTraceabilityPage } from "./pages/PlayerTraceabilityPage";
import { StudiosPage } from "./pages/StudiosPage";
import { WorkflowMonitorPage } from "./pages/WorkflowMonitorPage";
import { EpisodeSummary, User } from "./types";

const NAV_ITEMS = [
  { id: "dashboard", label: "Learning Hub", icon: BookOpen },
  { id: "generator", label: "Create Lesson", icon: Sparkles },
  { id: "player", label: "Tutor Room", icon: Headphones },
  { id: "ingestion", label: "Study Materials", icon: Database },
  { id: "library", label: "Concept Map", icon: Network },
  { id: "studios", label: "Voices & Video", icon: Sliders },
  { id: "workflow", label: "Pipeline", icon: Cpu },
  { id: "analytics", label: "Progress & Settings", icon: BarChart3 },
];

export function App() {
  const [activeTab, setActiveTab] = useState("dashboard");
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [authOpen, setAuthOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [user, setUser] = useState<User | null>(null);
  const [authChecked, setAuthChecked] = useState<boolean>(() => !getToken());
  const [episodes, setEpisodes] = useState<EpisodeSummary[]>([]);
  const [selectedEpisodeId, setSelectedEpisodeId] = useState<number>(1);
  const [activeJobId, setActiveJobId] = useState<string | null>(null);
  const [quickTopic, setQuickTopic] = useState("");
  const [quickUrl, setQuickUrl] = useState("");
  const [quickSourceIds, setQuickSourceIds] = useState<number[]>([]);

  const refreshEpisodes = () => {
    api
      .listEpisodes()
      .then((list) => {
        setEpisodes(list);
        if (list.length > 0 && !list.some((e: EpisodeSummary) => e.id === selectedEpisodeId)) {
          setSelectedEpisodeId(list[0].id);
        }
      })
      .catch(() => {});
  };

  useEffect(() => {
    const onExpired = () => {
      setToken(null);
      setUser(null);
      setEpisodes([]);
      setActiveTab("dashboard");
    };
    window.addEventListener("audible:unauthorized", onExpired);

    const tok = getToken();
    if (tok) {
      api
        .getMe()
        .then((u) => {
          setUser(u);
          refreshEpisodes();
        })
        .catch(() => setToken(null))
        .finally(() => setAuthChecked(true));
    } else {
      setAuthChecked(true);
    }

    return () => window.removeEventListener("audible:unauthorized", onExpired);
  }, []);

  const handleAuthSuccess = (authedUser: User) => {
    setUser(authedUser);
    setAuthOpen(false);
    refreshEpisodes();
  };

  const handleLogout = () => {
    api.logout().catch(() => {});
    setToken(null);
    setUser(null);
    setEpisodes([]);
    setActiveTab("dashboard");
  };

  const handleJobStarted = (jobId: string, episodeId: number) => {
    setActiveJobId(jobId);
    setSelectedEpisodeId(episodeId);
    setActiveTab("workflow");
    setTimeout(refreshEpisodes, 1500);
  };

  const activeNav = NAV_ITEMS.find((n) => n.id === activeTab);

  if (!authChecked) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#020617] text-sm font-medium text-slate-300">
        Loading your Personal Tutor workspace...
      </div>
    );
  }

  if (!user) {
    return <AuthModal locked onClose={() => {}} onSuccess={handleAuthSuccess} />;
  }

  return (
    <div className="flex min-h-screen flex-col bg-[#020617] text-slate-100">
      {/* Top Educational Academy Header */}
      <header className="sticky top-0 z-30 border-b border-slate-800/90 bg-[#060B16]/95 backdrop-blur-md">
        <div className="mx-auto flex max-w-[1440px] items-center justify-between gap-4 px-4 py-3 lg:px-8">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setMobileNavOpen(!mobileNavOpen)}
              className="rounded-lg border border-slate-800 bg-slate-900 p-1.5 text-slate-300 hover:text-white lg:hidden"
              aria-label="Toggle Navigation"
            >
              {mobileNavOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("dashboard")}
              className="flex items-center gap-3 text-left"
            >
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-blue-600 via-indigo-600 to-cyan-500 text-white shadow-md shadow-blue-950/60">
                <GraduationCap className="h-5 w-5" />
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <span className="text-base font-bold tracking-tight text-white">Audible</span>
                  <span className="hidden rounded-full border border-emerald-500/30 bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold text-emerald-300 sm:inline-flex items-center gap-1">
                    <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-pulse" />
                    Tutor Ready
                  </span>
                </div>
                <div className="text-[11px] font-medium text-blue-400">Personal AI Audio Tutor</div>
              </div>
            </button>
          </div>

          <div className="flex items-center gap-2.5">
            {episodes.length > 0 && (
              <select
                aria-label="Active Lesson Selector"
                value={selectedEpisodeId}
                onChange={(e) => setSelectedEpisodeId(Number(e.target.value))}
                className="hidden max-w-[260px] truncate rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 focus:border-blue-500 focus:outline-none md:block"
              >
                {episodes.map((ep) => (
                  <option key={ep.id} value={ep.id}>
                    Lesson #{ep.id} · {ep.title}
                  </option>
                ))}
              </select>
            )}

            {user ? (
              <div className="flex items-center gap-1.5">
                <button
                  onClick={() => setProfileOpen(true)}
                  className="inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-semibold text-slate-200 shadow-sm hover:border-slate-600 hover:bg-slate-800"
                >
                  <UserCog className="h-3.5 w-3.5 text-blue-400" />
                  <span>{user.full_name || user.username}</span>
                  <span className="hidden rounded bg-indigo-500/20 px-1.5 py-0.5 text-[10px] font-bold uppercase text-indigo-300 sm:inline">
                    {user.learning_level}
                  </span>
                </button>
                <button
                  onClick={handleLogout}
                  title="Sign Out"
                  className="rounded-lg border border-slate-700 bg-slate-900 p-1.5 text-slate-400 hover:border-rose-500/40 hover:text-rose-400"
                >
                  <LogOut className="h-4 w-4" />
                </button>
              </div>
            ) : (
              <button
                onClick={() => setAuthOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 py-1.5 text-xs font-semibold text-white shadow-sm hover:bg-blue-500"
              >
                <LogIn className="h-3.5 w-3.5" /> Sign In / Profile
              </button>
            )}
          </div>
        </div>

        {/* Horizontal Educational Pill Navigation Bar */}
        <nav className="hidden border-t border-slate-800/70 bg-slate-950/70 lg:block">
          <div className="mx-auto flex max-w-[1440px] items-center justify-between gap-2 px-8 py-2">
            <div className="flex flex-wrap items-center gap-1.5">
              {NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                const active = activeTab === item.id;
                return (
                  <button
                    key={item.id}
                    onClick={() => setActiveTab(item.id)}
                    className={`inline-flex items-center gap-2 rounded-lg px-3 py-1.5 text-xs font-semibold transition-all ${
                      active
                        ? "bg-blue-600/20 text-blue-300 ring-1 ring-blue-500/40 shadow-sm"
                        : "text-slate-400 hover:bg-slate-900 hover:text-slate-100"
                    }`}
                  >
                    <Icon className={`h-3.5 w-3.5 ${active ? "text-blue-400" : "text-slate-500"}`} />
                    <span>{item.label}</span>
                  </button>
                );
              })}
            </div>
            <div className="text-[11px] font-medium text-slate-500">
              Current: <span className="text-slate-300">{activeNav?.label || "Learning Hub"}</span>
            </div>
          </div>
        </nav>

        {mobileNavOpen && (
          <div className="border-t border-slate-800 bg-slate-950 p-3 lg:hidden">
            <div className="grid grid-cols-2 gap-1.5">
              {NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                return (
                  <button
                    key={item.id}
                    onClick={() => {
                      setActiveTab(item.id);
                      setMobileNavOpen(false);
                    }}
                    className={`inline-flex items-center gap-2 rounded-lg px-3 py-2 text-left text-xs font-medium ${
                      activeTab === item.id ? "bg-blue-600 text-white" : "bg-slate-900 text-slate-300 hover:bg-slate-800"
                    }`}
                  >
                    <Icon className="h-3.5 w-3.5 shrink-0" />
                    <span>{item.label}</span>
                  </button>
                );
              })}
            </div>
          </div>
        )}
      </header>

      {/* Main Study Canvas */}
      <main className="mx-auto w-full max-w-[1440px] flex-1 p-4 md:p-6 lg:p-8">
          {activeTab === "dashboard" && (
            <DashboardPage
              user={user}
              episodes={episodes}
              onNavigate={setActiveTab}
              onSelectEpisode={setSelectedEpisodeId}
              onQuickTopic={(t) => {
                setQuickTopic(t);
                setQuickUrl("");
                setQuickSourceIds([]);
                setActiveTab("generator");
              }}
            />
          )}
          {activeTab === "generator" && (
            <GeneratorPage
              initialTopic={quickTopic}
              initialUrl={quickUrl}
              initialSourceIds={quickSourceIds}
              onJobStarted={handleJobStarted}
            />
          )}
          {activeTab === "ingestion" && (
            <IngestionPage
              onGenerateFromSource={(sourceId, title, url) => {
                setQuickTopic(title);
                setQuickUrl(url || "");
                setQuickSourceIds(sourceId > 0 ? [sourceId] : []);
                setActiveTab("generator");
              }}
            />
          )}
          {activeTab === "workflow" && (
            <WorkflowMonitorPage
              activeJobId={activeJobId}
              onOpenEpisode={(epId) => {
                refreshEpisodes();
                setSelectedEpisodeId(epId);
                setActiveTab("player");
              }}
            />
          )}
          {activeTab === "player" && (
            <PlayerTraceabilityPage
              episodeId={selectedEpisodeId}
              episodes={episodes}
              user={user}
              onSelectEpisode={setSelectedEpisodeId}
              onFollowUpStarted={handleJobStarted}
            />
          )}
          {activeTab === "studios" && (
            <StudiosPage
              episodeId={selectedEpisodeId}
              episodes={episodes}
              onSelectEpisode={setSelectedEpisodeId}
            />
          )}
          {activeTab === "library" && (
            <KnowledgeGraphPage
              episodes={episodes}
              selectedEpisodeId={selectedEpisodeId}
              onSelectEpisode={(id) => {
                setSelectedEpisodeId(id);
                setActiveTab("player");
              }}
              onRefreshEpisodes={refreshEpisodes}
            />
          )}
          {activeTab === "analytics" && <AnalyticsAdminPage user={user} />}
      </main>

      {authOpen && <AuthModal onClose={() => setAuthOpen(false)} onSuccess={handleAuthSuccess} />}
      {profileOpen && user && (
        <ProfileModal user={user} onClose={() => setProfileOpen(false)} onUpdated={setUser} />
      )}
    </div>
  );
}

export default App;
