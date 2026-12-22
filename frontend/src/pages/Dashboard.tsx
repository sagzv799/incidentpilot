
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

import { incidentApi } from "../api/client";
import { can, type User } from "../api/types";


export default function Dashboard({ user }: { user: User }) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [serviceName, setServiceName] = useState("");
  const [description, setDescription] = useState("");

  const incidents = useQuery({
    queryKey: ["incidents"],
    queryFn: incidentApi.list,
    refetchInterval: 3000,
  });

  const services = useQuery({
    queryKey: ["services"],
    queryFn: incidentApi.services,
    staleTime: 60_000,
  });

  const create = useMutation({
    mutationFn: incidentApi.create,

    onSuccess: async (incident) => {
      await queryClient.invalidateQueries({
        queryKey: ["incidents"],
      });

      navigate(`/incidents/${incident.id}`);
    },
  });

  const records = incidents.data ?? [];

  const investigating = records.filter((incident) =>
    ["pending", "investigating", "resuming"].includes(
      incident.status
    )
  ).length;

  const awaitingApproval = records.filter(
    (incident) =>
      incident.status === "awaiting_approval"
  ).length;

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <p className="eyebrow">OPERATIONS OVERVIEW</p>
          <h1>Incidents</h1>
          <p>
            Monitor autonomous incident investigations.
          </p>
        </div>
      </header>

      <div className="stats-grid">
        <div className="panel stat">
          <span>Total incidents</span>
          <strong>{records.length}</strong>
        </div>

        <div className="panel stat">
          <span>Investigating</span>
          <strong>{investigating}</strong>
        </div>

        <div className="panel stat">
          <span>Awaiting approval</span>
          <strong>{awaitingApproval}</strong>
        </div>
      </div>

      {can(user, "responder") && (
        <section className="panel">
          <h2>Create an investigation</h2>

          <form
            className="incident-form"
            onSubmit={(event) => {
              event.preventDefault();

              create.mutate({
                service_name: serviceName,
                description,
              });
            }}
          >
            <label htmlFor="service">Service</label>

            <input
              id="service"
              list="known-services"
              required
              maxLength={120}
              value={serviceName}
              onChange={(e) =>
                setServiceName(e.target.value)
              }
              placeholder="Choose or type a service"
            />

            <datalist id="known-services">
              {services.data?.map((name) => (
                <option key={name} value={name} />
              ))}
            </datalist>

            <label htmlFor="description">
              Incident description
            </label>

            <textarea
              id="description"
              rows={3}
              required
              minLength={5}
              value={description}
              onChange={(e) =>
                setDescription(e.target.value)
              }
              placeholder="Describe the observed problem..."
            />

            <button
              type="submit"
              disabled={create.isPending}
            >
              {create.isPending
                ? "Creating..."
                : "Start investigation"}
            </button>

            {create.isError && (
              <p role="alert" className="error">
                {create.error.message}
              </p>
            )}
          </form>
        </section>
      )}

      <section className="panel">
        <div className="section-heading">
          <h2>Recent incidents</h2>

          <button
            className="secondary-button"
            onClick={() => incidents.refetch()}
          >
            Refresh
          </button>
        </div>

        {incidents.isPending && <p>Loading incidents...</p>}

        {incidents.isError && (
          <p role="alert" className="error">
            {incidents.error.message}
          </p>
        )}

        {incidents.isSuccess && records.length === 0 && (
          <p>No incidents yet. Create one above.</p>
        )}

        {records.length > 0 && (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Service</th>
                  <th>Status</th>
                  <th>Created</th>
                  <th>Investigation</th>
                </tr>
              </thead>

              <tbody>
                {records.map((incident) => (
                  <tr key={incident.id}>
                    <td>
                      <strong>
                        {incident.service_name}
                      </strong>
                      <div className="muted">
                        {incident.description}
                      </div>
                    </td>

                    <td>
                      <span className="status">
                        {incident.status}
                      </span>
                    </td>

                    <td>
                      {new Date(
                        incident.created_at
                      ).toLocaleString()}
                    </td>

                    <td>
                      <Link
                        to={`/incidents/${incident.id}`}
                      >
                        View details
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
