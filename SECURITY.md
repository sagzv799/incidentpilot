# Security policy

## Report a vulnerability

Please don't open a public issue. Use **Security → Report a vulnerability** on
this repository's GitHub page to send a private report. Include the affected
version or commit, the steps to reproduce, and the impact.

## Supported versions

The project is pre-1.0. Only the latest commit on `main` gets security fixes.

## What to know before you deploy

- Metrics and log lines are sent to the model provider you configure. Check that
  your organization allows this.
- Log content can try to influence the model (prompt injection). Treat every
  report and proposal as advice to verify.
- Approving a proposal records a decision. It doesn't run anything.
