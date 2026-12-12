import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { api, setToken } from "../api/client";

const MOCK_USER = {
  id: 2,
  email: "demo@audible.ai",
  username: "demo",
  full_name: "Alex Mercer",
  role: "user",
  learning_level: "intermediate",
  preferred_language: "en",
  interests: ["Agentic AI", "RAG"],
};

describe("Audible Personal Tutor Studio", () => {
  beforeEach(() => {
    setToken(null);
    vi.restoreAllMocks();
  });

  it("blocks access and shows Sign In screen when user is not signed in", () => {
    render(<App />);
    expect(screen.getByText(/Sign In to Audible/i)).toBeInTheDocument();
    expect(screen.getByText(/Authentication required to access your personal tutor workspace/i)).toBeInTheDocument();
    expect(screen.queryByText(/Personal Tutor Lesson Builder/i)).not.toBeInTheDocument();
  });

  it("allows authenticated users to navigate across Create Lesson, Pipeline, Study Materials, and Progress & Settings", async () => {
    setToken("test-token");
    vi.spyOn(api, "getMe").mockResolvedValue(MOCK_USER);
    vi.spyOn(api, "listEpisodes").mockResolvedValue([]);

    render(<App />);
    await waitFor(() => {
      expect(screen.getAllByText(/Create Lesson/i).length).toBeGreaterThan(0);
    });

    fireEvent.click(screen.getAllByText(/Create Lesson/i)[0]);
    expect(screen.getByText(/Personal Tutor Lesson Builder/i)).toBeInTheDocument();

    fireEvent.click(screen.getAllByText(/Pipeline/i)[0]);
    expect(screen.getByText(/Lesson Generation Pipeline/i)).toBeInTheDocument();

    fireEvent.click(screen.getAllByText(/Study Materials/i)[0]);
    expect(screen.getByText(/Study Materials & Sources/i)).toBeInTheDocument();

    fireEvent.click(screen.getAllByText(/Progress & Settings/i)[0]);
    expect(screen.getByText(/Learning Progress, Settings & Admin/i)).toBeInTheDocument();
  });
});
