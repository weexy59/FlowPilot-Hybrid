# FlowPilot hybrid intelligence architecture

FlowPilot uses local text classifiers and a constrained graph composer for supported workflow requests. The generated draft uses the same schema, editor, versioning, and execution engine as an administrator-authored workflow. Configured Gemini fallback handles complex requests. Execution approval and rejection continue to require human decisions.

## Request routing

1. The Flask API authenticates the caller and validates the payload. Workflow authoring, model operations, and optimization require an administrator.
2. Word and character n-gram classifiers estimate category and request intent. Explicit category terms and manual category selection resolve common requests. Conflicting categories trigger a clarification. A model-only category must meet the configured confidence threshold.
3. The composer uses the category’s intake schema and extracts common field requests, numeric thresholds, reviewer groups, document requirements, dates, and event choices. The resulting graph passes the same validation used for publication.
4. Supported local edits and diagnostics return a preview. A bounded Gemini call can handle unsupported requests in a configured fallback mode. Graphs from either source pass the same validation.
5. Source, elapsed time, request type, confidence, model version, and outcome are written to the processing log. Logs omit prompts, responses, credentials, names, and submitted form data.

| Mode | Generation behavior |
| --- | --- |
| `local_only` | Run local tasks and ask for clarification when needed. |
| `gemini_disabled` | Enforce offline operation even when a Gemini key exists. |
| `hybrid` | Prefer local workflows and allow fallback for identified unsupported requests or advanced edits. |
| `gemini_fallback` | Prefer local workflows and also allow a nonambiguous unclassified request to try Gemini. |

A Gemini key is optional in every mode. The dashboard reports whether fallback is configured. A configured key still needs a successful provider call to establish live access.

## Workflow policies

| Category | Deterministic behavior and review |
| --- | --- |
| Student leave | Validate the date range, calculate inclusive duration, flag overlaps and repeated submissions, and route qualifying requests from faculty to HOD. The threshold is editable. |
| Student admission | Collect academic details and documents, evaluate configured marks and deadline rules, and route policy exceptions for explicit administrative review. |
| Event registration | Evaluate eligibility, require faculty approval, then atomically allocate capacity. A unique event and account registration prevents a second seat or waitlist entry. A full event waitlists the applicant. Exact identifier matches across accounts are flagged for verification. |
| Purchase request | Compute quantity times unit cost, route above-threshold requests to an administrator, and retain supporting quotations and unusual-amount signals. |
| Club membership | Collect experience, interests and motivation. Apply configurable eligibility defaults and per-club overrides, then route to a coordinator or exception reviewer. |
| Other supported categories | Scholarships, internships, equipment loans, grievances, document verification, general approval, and custom intake reuse the same form, review, branch and notification components. |

Confirmation and waitlisting are registration outcomes determined by an approved request and actual inventory. Anomaly, priority, and eligibility signals remain distinct from the human approval decision. Waitlist entries persist in order of placement. Moving a waitlisted applicant into a subsequently released seat requires a future promotion workflow.

## Application intelligence and review

The submission service validates dynamic forms, identifies missing attachments, checks configurable identifiers and date conflicts, and applies an Isolation Forest to derived numeric signals. The priority model evaluates timing, completeness, urgency indicators, duplicate signals, configured thresholds, eligibility, and capacity pressure. The rules-based score and trained prediction are displayed separately. Per-instance changes against reference values provide supporting factors. Reviewers can save flag acknowledgments, a human priority and correction notes. The latest human priority is used for review queue sorting and filtering while the original model prediction stays in the analysis record.

Existing analysis and feature snapshot tables store predictions and validated features. The application engine retains the student’s submitted answers. A reviewer records a correction note without silently changing the original submission.

## Scoped assistant and optimization

The assistant uses ORM queries over records visible to the authenticated caller. Administrators can query event inventory and aggregate counts. Faculty queries are scoped to eligible pending or previously decided approvals. Student queries are scoped to their own applications and expose status and completeness. Saved predictions are explicitly labeled. Raw queries, personal identifiers, and private records are excluded from processing logs. Basic data retrieval runs locally.

The optimizer identifies invalid links, missing branches and reviewers, unreachable nodes, duplicated or redundant approvals, missing notifications and escalations, complexity, and pending-stage bottlenecks. It validates constructive proposals before returning them. Administrators can apply a proposal to an editor draft and publish after reviewing it.

## Database upgrade

Run `flask --app backend.app upgrade-hybrid` before restarting an existing installation. The additive upgrade creates the processing log, training history, review annotation, event inventory, and event registration tables through SQLAlchemy metadata. Existing workflows, versions, runs, and application records are preserved. The same definitions initialize a fresh database. Event inventory and approval decisions use database constraints and atomic writes so separate requests cannot claim the same seat or decision.

## Local limits

Local generation supports a constrained set of language patterns. Use an explicit category, phrases such as “capacity of 25”, “over 500”, or “fields: …”, and the existing visual editor for details. The classifier evaluation and the anomaly and priority models use synthetic data. Validate their usefulness and error rates on representative, appropriately governed data before operational reliance.
