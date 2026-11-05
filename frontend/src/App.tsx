
import { useState } from "react";
import {
  Link,
  Route,
  Routes,
  Navigate,
} from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";

import { hasApiKey, setApiKey } from "./api/client";
import Dashboard from "./pages/Dashboard";
import IncidentDetail from "./pages/IncidentDetail";

export default function App() {
  const [connected, setConnected] = useState(hasApiKey());
  const [keyInput, setKeyInput] = useState("");
  const queryClient = useQueryClient();

  function connect() {
    if (!keyInput.trim()) return;

    setApiKey(keyInput);
    setKeyInput("");
    queryClient.clear();
    setConnected(true);
  }

  function disconnect() {
    setApiKey("");
    queryClient.clear();
    setConnected(false);
  }

  if (!connected) {
    return (
      <main className="connect-page">
        <form
          className="panel connect-card"
          onSubmit={(event) => {
            event.preventDefault();
            connect();
          }}
        >
          <h1>IncidentPilot</h1>
          <p>
            Connect to your local IncidentPilot API.
          </p>

          <label htmlFor="api-key">Development API key</label>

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

          <small>
            The key is kept in memory and cleared
            when the page reloads.
          </small>
        </form>
      </main>
    );
  }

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
          <button
            className="secondary-button"
            onClick={disconnect}
          >
            Disconnect
          </button>
        </div>
      </aside>

      <main className="main-content">
        <Routes>
          <Route path="/" element={<Dashboard />} />

          <Route
            path="/incidents/:id"
            element={<IncidentDetail />}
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
