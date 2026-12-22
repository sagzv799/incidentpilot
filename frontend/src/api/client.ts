
import type {
  Incident,
  IncidentCreate,
  IncidentGraphState,
  DecisionRequest,
  User,
} from "./types";

let apiKey = "";

export function setApiKey(key: string) {
  apiKey = key.trim();
}

export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const response = await fetch(`/api/v1${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      // Proves the request came from this app, not another website.
      "X-IncidentPilot-Client": "dashboard",
      ...(apiKey ? { "X-API-Key": apiKey } : {}),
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

    throw new ApiError(message, response.status);
  }

  return response.json() as Promise<T>;
}

export const authApi = {
  async config(): Promise<{ sso: boolean }> {
    const response = await fetch("/auth/config");
    if (!response.ok) {
      throw new ApiError("The API is unavailable.", response.status);
    }
    return response.json();
  },

  // Null means nobody is signed in.
  async me(): Promise<User | null> {
    try {
      return await request<User>("/me");
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        return null;
      }
      throw error;
    }
  },

  async logout(): Promise<void> {
    setApiKey("");
    await fetch("/auth/logout", { method: "POST" });
  },
};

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

  retry(id: string): Promise<Incident> {
    return request(
      `/incidents/${encodeURIComponent(id)}/retry`,
      { method: "POST" }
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
