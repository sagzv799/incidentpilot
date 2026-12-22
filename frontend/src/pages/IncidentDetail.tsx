
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

import { incidentApi } from "../api/client";
import {
  can,
  type DecisionRequest,
  type User,
} from "../api/types";


export default function IncidentDetail({ user }: { user: User }) {
  const { id } = useParams<{ id: string }>();
  const queryClient = useQueryClient();

  const [reviewer, setReviewer] = useState("");
  const [reason, setReason] = useState("");

  const incident = useQuery({
    queryKey: ["incident", id],
    queryFn: () => incidentApi.get(id!),
    enabled: Boolean(id),
    refetchInterval: 3000,
  });

  const state = useQuery({
    queryKey: ["incident-state", id],
    queryFn: () => incidentApi.getState(id!),
    enabled: Boolean(id),
    refetchInterval: 3000,
  });

  const decide = useMutation({
    mutationFn: (payload: DecisionRequest) =>
      incidentApi.submitDecision(id!, payload),

    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: ["incident", id],
        }),
        queryClient.invalidateQueries({
          queryKey: ["incident-state", id],
        }),
        queryClient.invalidateQueries({
          queryKey: ["incidents"],
        }),
      ]);
    },
  });

  const retry = useMutation({
    mutationFn: () => incidentApi.retry(id!),
    onSuccess: () =>
      queryClient.invalidateQueries({
        queryKey: ["incident", id],
      }),
  });

  // People who sign in are recorded under their own name.
  const needsReviewer = user.kind === "api_key";
  const canSubmit =
    Boolean(reason.trim()) &&
    (!needsReviewer || Boolean(reviewer.trim()));

  if (!id) return <p>Invalid incident ID.</p>;

  if (incident.isPending) {
    return <p>Loading incident...</p>;
  }

  if (incident.isError) {
    return (
      <p role="alert" className="error">
        {incident.error.message}
      </p>
    );
  }

  const record = incident.data;
  const graph = state.data;
  const values = graph?.values;

  const isAwaitingApproval =
    record.status === "awaiting_approval" &&
    (graph?.pending_approvals.length ?? 0) > 0;

  function submitDecision(
    decision: "approve" | "reject"
  ) {
    if (!canSubmit) return;

    decide.mutate({
      decision,
      reviewer: needsReviewer ? reviewer : undefined,
      reason,
    });
  }

  return (
    <div className="page">
      <Link to="/" className="back-link">
        ← Back to incidents
      </Link>

      <header className="page-header">
        <div>
          <p className="eyebrow">INCIDENT INVESTIGATION</p>
          <h1>{record.service_name}</h1>
          <p>{record.description}</p>
          <p className="muted">ID: {record.id}</p>
        </div>

        <span className="status">
          {record.status}
        </span>
      </header>

      {record.error_message && (
        <div className="panel error">
          {record.error_message}
          {record.status === "failed" && can(user, "responder") && (
            <div className="actions">
              <button
                disabled={retry.isPending}
                onClick={() => retry.mutate()}
              >
                Try again
              </button>
            </div>
          )}
          {retry.isError && <p role="alert">{retry.error.message}</p>}
        </div>
      )}

      {state.isError && (
        <div className="panel error" role="alert">
          Could not load graph state: {state.error.message}
        </div>
      )}

      <section className="panel">
        <h2>Execution status</h2>

        <p>
          <strong>Current status:</strong>{" "}
          {record.status}
        </p>

        <p>
          <strong>Investigation rounds:</strong>{" "}
          {values?.rounds ?? 0}
        </p>

        <p>
          <strong>Next graph nodes:</strong>{" "}
          {graph?.next_nodes.join(", ") || "None"}
        </p>

        {state.isPending && <p>Loading graph state...</p>}
      </section>

      <section className="panel">
        <h2>Specialist findings</h2>

        {!values?.findings?.length && (
          <p className="muted">
            No investigation findings yet.
          </p>
        )}

        {values?.findings?.map((finding, index) => (
          <article className="finding" key={index}>
            <h3>{finding.specialty} analysis</h3>

            <pre className="report">
              {finding.analysis}
            </pre>
          </article>
        ))}
      </section>

      <section className="panel">
        <h2>Root-cause analysis</h2>

        <pre className="report">
          {values?.report ||
            "The investigation report is not ready."}
        </pre>
      </section>

      {values?.remediation && (
        <section className="panel">
          <h2>Remediation proposal</h2>

          <dl className="details-list">
            <dt>Proposed action</dt>
            <dd>{values.remediation.action}</dd>

            <dt>Risk</dt>
            <dd>{values.remediation.risk}</dd>

            <dt>Justification</dt>
            <dd>
              {values.remediation.justification}
            </dd>

            <dt>Expected outcome</dt>
            <dd>
              {values.remediation.expected_outcome}
            </dd>
          </dl>
        </section>
      )}

      {isAwaitingApproval && !can(user, "approver") && (
        <section className="panel approval-panel">
          <h2>Waiting for approval</h2>
          <p>Someone with the approver role needs to review this proposal.</p>
        </section>
      )}

      {isAwaitingApproval && can(user, "approver") && (
        <section className="panel approval-panel">
          <h2>Human approval required</h2>

          <p>
            Review the evidence and remediation
            proposal before proceeding.
          </p>

          {needsReviewer && (
            <>
              <label htmlFor="reviewer">
                Reviewer identifier
              </label>

              <input
                id="reviewer"
                value={reviewer}
                onChange={(e) =>
                  setReviewer(e.target.value)
                }
                placeholder="Your name or email"
              />
            </>
          )}

          <label htmlFor="reason">
            Decision rationale
          </label>

          <textarea
            id="reason"
            value={reason}
            onChange={(e) =>
              setReason(e.target.value)
            }
            placeholder="Explain your decision"
            rows={3}
          />

          <div className="actions">
            <button
              disabled={decide.isPending || !canSubmit}
              onClick={() => submitDecision("approve")}
            >
              Approve proposal
            </button>

            <button
              className="danger-button"
              disabled={decide.isPending || !canSubmit}
              onClick={() => submitDecision("reject")}
            >
              Reject proposal
            </button>
          </div>

          {decide.isError && (
            <p role="alert" className="error">
              {decide.error.message}
            </p>
          )}

          {decide.isSuccess && (
            <p role="status">
              Decision accepted. Refreshing status...
            </p>
          )}

          <p className="muted">
            Approval records the decision.
            It does not execute remediation.
          </p>
        </section>
      )}

      {values?.approval && (
        <section className="panel">
          <h2>Review decision</h2>

          <p>
            <strong>Decision:</strong>{" "}
            {values.approval.approved
              ? "Approved"
              : "Rejected"}
          </p>

          <p>
            <strong>Reviewer:</strong>{" "}
            {values.approval.reviewer}
          </p>

          <p>
            <strong>Reason:</strong>{" "}
            {values.approval.reason}
          </p>
        </section>
      )}
    </div>
  );
}
