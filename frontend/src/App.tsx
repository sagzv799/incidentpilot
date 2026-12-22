import { useState } from "react";
import {
  Link,
  Route,
  Routes,
  Navigate,
} from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";

import { authApi, setApiKey } from "./api/client";
import type { User } from "./api/types";
import Dashboard from "./pages/Dashboard";
import IncidentDetail from "./pages/IncidentDetail";

function SignIn({ onKey }: { onKey: (key: string) => Promise<boolean> }) {
  const [keyInput, setKeyInput] = useState("");
  const [error, setError] = useState("");
  const config = useQuery({
    queryKey: ["auth-config"],
    queryFn: authApi.config,
  });

  async function connect() {
    setError("");
    try {
      if (!(await onKey(keyInput))) setError("That API key isn't valid.");
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "Sign-in failed.");
    }
    setKeyInput("");
  }

  return (
    <main className="connect-page">
      <form
        className="panel connect-card"
        onSubmit={(event) => {
          event.preventDefault();
          void connect();
        }}
      >
        <h1>IncidentPilot</h1>

        {config.data?.sso && (
          <>
            <a className="button-link" href="/auth/login">
              Sign in with your organization
            </a>
            <p className="muted">Or use an API key:</p>
          </>
        )}

        <label htmlFor="api-key">API key</label>

        <input
          id="api-key"
          type="password"
          autoComplete="off"
          value={keyInput}
          onChange={(e) => setKeyInput(e.target.value)}
          placeholder="Enter your API key"
          required
        />

        <button type="submit">Connect</button>

        {(error || config.isError) && (
          <p role="alert" className="error">
            {error || "The API is unavailable."}
          </p>
        )}

        <small>
          The key is kept in memory and cleared
          when the page reloads.
        </small>
      </form>
    </main>
  );
}

export default function App() {
  const queryClient = useQueryClient();

  // Checked again now and then, so an expired session returns to sign-in.
  const me = useQuery({
    queryKey: ["me"],
    queryFn: authApi.me,
    refetchInterval: 60_000,
  });

  function switchUser(user: User | null) {
    // Drop what the last person saw, but keep "me": this page is watching it.
    queryClient.removeQueries({
      predicate: (query) => query.queryKey[0] !== "me",
    });
    queryClient.setQueryData(["me"], user);
  }

  async function connectWithKey(key: string) {
    setApiKey(key);
    const user = await authApi.me();
    if (!user) {
      setApiKey("");
      return false;
    }
    switchUser(user);
    return true;
  }

  async function signOut() {
    await authApi.logout();
    switchUser(null);
  }

  if (me.isPending) return <p>Loading...</p>;

  const user = me.data;
  if (!user) return <SignIn onKey={connectWithKey} />;

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <Link to="/" className="brand">
          ◈ IncidentPilot
        </Link>

        <nav>
          <Link to="/">Incidents</Link>
        </nav>

        <div className="sidebar-footer">
          <p className="muted">
            {user.name}
            <br />
            {user.role}
          </p>
          <button
            className="secondary-button"
            onClick={() => void signOut()}
          >
            Sign out
          </button>
        </div>
      </aside>

      <main className="main-content">
        <Routes>
          <Route path="/" element={<Dashboard user={user} />} />

          <Route
            path="/incidents/:id"
            element={<IncidentDetail user={user} />}
          />

          <Route
            path="*"
            element={<Navigate to="/" replace />}
          />
        </Routes>
      </main>
    </div>
  );
}
