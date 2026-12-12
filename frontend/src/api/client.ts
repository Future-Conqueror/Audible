const API_BASE = "/api/v1";

export function getToken(): string | null {
  return localStorage.getItem("audible_token");
}

export function setToken(token: string | null): void {
  if (token) {
    localStorage.setItem("audible_token", token);
  } else {
    localStorage.removeItem("audible_token");
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {
    ...(options.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, {
    credentials: "same-origin",
    ...options,
    headers,
  });
  if (!res.ok) {
    if (res.status === 401 && !path.startsWith("/auth/")) {
      setToken(null);
      window.dispatchEvent(new Event("audible:unauthorized"));
    }
    const errBody = await res.json().catch(() => null);
    const fallbackMsg =
      res.status >= 500
        ? "Backend server is not running on port 8000. Start the backend (run start.bat or uvicorn on port 8000) and try again."
        : res.statusText || `Request failed (${res.status})`;
    throw new Error(errBody?.detail || fallbackMsg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  // Auth
  login: (username_or_email: string, password: string) =>
    request<{ access_token: string; user: any }>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ username_or_email, password }),
    }),
  register: (payload: Record<string, unknown>) =>
    request<{ access_token: string; user: any }>("/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  logout: () => request<{ status: string }>("/auth/logout", { method: "POST" }),
  getMe: () => request<any>("/auth/me"),
  updateMe: (payload: Record<string, unknown>) =>
    request<any>("/auth/me", { method: "PATCH", body: JSON.stringify(payload) }),

  // Sources
  listSources: () => request<any[]>("/sources"),
  ingestSource: (payload: Record<string, unknown>) =>
    request<any>("/sources/ingest", { method: "POST", body: JSON.stringify(payload) }),
  uploadPdf: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return request<any>("/sources/upload-pdf", { method: "POST", body: fd });
  },
  getSourcePassages: (id: number) => request<any[]>(`/sources/${id}/passages`),
  deleteSource: (id: number) => request<any>(`/sources/${id}`, { method: "DELETE" }),

  // Hosts
  listHosts: () => request<any[]>("/hosts"),
  createHost: (payload: Record<string, unknown>) =>
    request<any>("/hosts", { method: "POST", body: JSON.stringify(payload) }),
  deleteHost: (id: number) => request<any>(`/hosts/${id}`, { method: "DELETE" }),

  // Episodes
  listEpisodes: () => request<any[]>("/episodes"),
  getEpisode: (id: number) => request<any>(`/episodes/${id}`),
  deleteEpisode: (id: number) => request<any>(`/episodes/${id}`, { method: "DELETE" }),
  generateEpisode: (payload: Record<string, unknown>) =>
    request<{ job_id: string; episode_id: number; status: string }>("/episodes/generate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  followUpEpisode: (epId: number, focusTopic: string, duration = 5) =>
    request<{ job_id: string; episode_id: number; status: string }>(`/episodes/${epId}/follow-up`, {
      method: "POST",
      body: JSON.stringify({ focus_topic: focusTopic, duration_target_min: duration }),
    }),
  addSegment: (epId: number, payload: Record<string, unknown>) =>
    request<any>(`/episodes/${epId}/segments`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateSegment: (epId: number, segId: number, payload: Record<string, unknown>) =>
    request<any>(`/episodes/${epId}/segments/${segId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteSegment: (epId: number, segId: number) =>
    request<any>(`/episodes/${epId}/segments/${segId}`, { method: "DELETE" }),
  reproduceAudio: (epId: number) =>
    request<any>(`/episodes/${epId}/reproduce-audio`, { method: "POST" }),

  // Chat & Micro-Quiz
  getMicroQuiz: (epId: number) => request<any>(`/episodes/${epId}/micro-quiz`),
  getChat: (epId: number) => request<any[]>(`/episodes/${epId}/chat`),
  sendChat: (epId: number, message: string, mode = "qa") =>
    request<any>(`/episodes/${epId}/chat`, {
      method: "POST",
      body: JSON.stringify({ message, mode }),
    }),

  // Workflows
  listWorkflows: () => request<any[]>("/workflows"),
  getWorkflow: (jobId: string) => request<any>(`/workflows/${jobId}`),
  approveWorkflow: (jobId: string) =>
    request<any>(`/workflows/${jobId}/approve`, { method: "POST" }),

  // Knowledge Graph & Newsroom
  getKnowledgeGraph: (q = "", episodeId?: number | null) => {
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (episodeId) params.set("episode_id", String(episodeId));
    return request<any>(`/knowledge-graph?${params.toString()}`);
  },
  rebuildKnowledgeGraph: (episodeId?: number | null) =>
    request<any>(episodeId ? `/knowledge-graph/rebuild?episode_id=${episodeId}` : "/knowledge-graph/rebuild", {
      method: "POST",
    }),
  listNewsroom: () => request<any[]>("/newsroom"),
  createMonitor: (payload: Record<string, unknown>) =>
    request<any>("/newsroom", { method: "POST", body: JSON.stringify(payload) }),
  scanMonitor: (id: number) => request<any>(`/newsroom/${id}/scan`, { method: "POST" }),
  deleteMonitor: (id: number) => request<any>(`/newsroom/${id}`, { method: "DELETE" }),

  // Analytics, Recommendations, Settings, Admin
  getAnalytics: () => request<any>("/analytics"),
  getRecommendations: () => request<any>("/recommendations"),
  getSettings: () => request<any>("/settings"),
  updateSettings: (payload: Record<string, unknown>) =>
    request<any>("/settings", { method: "PATCH", body: JSON.stringify(payload) }),
  getAdminOverview: () => request<any>("/admin/overview"),
  updateUserRole: (userId: number, role: string) =>
    request<any>(`/admin/users/${userId}/role?role=${role}`, { method: "PATCH" }),
};

export function createWorkflowSocket(jobId: string, onEvent: (ev: any) => void): WebSocket | null {
  try {
    const proto = window.location.protocol === "https:" ? "wss" : "ws";
    const tok = getToken();
    const q = tok ? `?token=${encodeURIComponent(tok)}` : "";
    const ws = new WebSocket(`${proto}://${window.location.host}/ws/jobs/${jobId}${q}`);
    ws.onmessage = (msg) => {
      try {
        onEvent(JSON.parse(msg.data));
      } catch {
        // ignore non-JSON frames
      }
    };
    return ws;
  } catch {
    return null;
  }
}
