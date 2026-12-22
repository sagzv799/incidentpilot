
import type {
  Incident,
  IncidentCreate,
  IncidentGraphState,
  DecisionRequest,
} from "./types";

let apiKey = "";

export function setApiKey(key: string) {
  apiKey = key.trim();
}

export function hasApiKey() {
  return apiKey.length > 0;
}

async function request<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  if (!apiKey) {
    throw new Error("Enter your API key first.");
  }

  const response = await fetch(`/api/v1${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      "X-API-Key": apiKey,
      ...options.headers,
    },
  });

  if (!response.ok) {
    let message = `Request failed: ${response.status}`;

    try {
      const body = await response.json();
      if (typeof body.detail === "string") {
        message = body.detail;
      }
    } catch {
      // Use the default HTTP error message.
    }

    throw new Error(message);
  }

  return response.json() as Promise<T>;
}

export const incidentApi = {
  services(): Promise<string[]> {
    return request("/services");
  },

  list(): Promise<Incident[]> {
    return request("/incidents");
  },

  get(id: string): Promise<Incident> {
    return request(`/incidents/${encodeURIComponent(id)}`);
  },

  create(payload: IncidentCreate): Promise<Incident> {
    return request("/incidents", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  getState(id: string): Promise<IncidentGraphState> {
    return request(
      `/incidents/${encodeURIComponent(id)}/state`
    );
  },

  submitDecision(
    id: string,
    decision: DecisionRequest
  ): Promise<{ incident_id: string; status: string }> {
    return request(
      `/incidents/${encodeURIComponent(id)}/decision`,
      {
        method: "POST",
        body: JSON.stringify(decision),
      }
    );
  },
};
