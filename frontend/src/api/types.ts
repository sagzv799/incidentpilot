
export interface Incident {
  id: string;
  service_name: string;
  description: string;
  status: string;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface IncidentCreate {
  service_name: string;
  description: string;
}

export interface Finding {
  specialty: string;
  analysis: string;
}

export interface Remediation {
  action: string;
  justification: string;
  risk: "low" | "medium" | "high";
  expected_outcome: string;
}

export interface Approval {
  approved: boolean;
  reviewer: string;
  reason: string;
}

export interface GraphValues {
  incident_id?: string;
  service_name?: string;
  findings?: Finding[];
  rounds?: number;
  reasoning?: string;
  report?: string;
  status?: string;
  remediation?: Remediation;
  approval?: Approval;
}

export interface IncidentGraphState {
  incident_id: string;
  status: string;
  values: GraphValues;
  next_nodes: string[];
  pending_approvals: Record<string, unknown>[];
}

export interface DecisionRequest {
  decision: "approve" | "reject";
  reviewer?: string;
  reason: string;
}

const ROLES = ["viewer", "responder", "approver", "admin"] as const;

export type Role = (typeof ROLES)[number];

export interface User {
  name: string;
  role: Role;
  kind: "user" | "api_key";
}

// The API enforces roles. This only hides what would be refused.
export function can(user: User, role: Role) {
  return ROLES.indexOf(user.role) >= ROLES.indexOf(role);
}
