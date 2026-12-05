# FlowPilot hackathon guide

## Abstract

FlowPilot helps institutions turn process descriptions into executable workflows. A coordinator can draft with Gemini, review or edit the graph, then publish a version students can use. Flask renders the saved form definition through the React client and interprets the saved graph when a student submits a request. Human reviews pause and resume runs through the database. Application Intelligence highlights missing details and predicts priority using a scikit-learn model trained on synthetic records. The platform records decisions, notifications and node-level execution so participants can see what happened.

## Problem and objective

Routine requests are often spread across chat messages, email and spreadsheets. Requesters lack a reliable status, reviewers receive inconsistent information, and coordinators have to piece together how individual cases were handled. FlowPilot gives administrators a configurable way to capture the process, gives students a tracking ID and lets reviewers act from an assigned queue.

The project demonstrates natural-language workflow generation, visual graph editing, dynamic cross-workflow forms, multi-stage human decisions, persistent execution, and explainable decision support.

## Method and technical approach

- Gemini converts an administrator’s description into a typed graph. Flask normalizes node configs, validates the graph and enforces a review-and-publish step.
- The application is bound to a version at submission. The interpreter executes allowlisted steps, records node events, and pauses at corrections, approvals or a scheduled delay.
- Faculty scope combines authenticated role, assignment and department. An atomic state change prevents a second reviewer or repeated click from deciding the same step.
- Application Intelligence uses form requirements, rule-based anomaly flags, separate scoring and a fitted classifier. Reviewer-side explanations describe feature and model output changes. Students see their own completeness feedback.
- React Router and React Flow support authoring and navigation. Recharts displays real execution and analysis records retrieved through the API.

## Two-minute pitch

**0:00–0:25** — A student asks for leave. They email a lecturer, wait for an answer and eventually ask again. The coordinator tracks the request in a spreadsheet. When a longer leave needs an HOD decision, everyone has to remember one more handoff. This is a small process, and institutions run dozens like it.

**0:25–0:50** — FlowPilot lets the coordinator describe the process once. Gemini creates a draft with an intake form, faculty review, conditions and notifications. The coordinator checks the draft in a visual editor and publishes it. The published graph becomes the form the student sees and the instructions Flask actually executes.

**0:50–1:25** — Rahul submits a request and gets a tracking ID. The run reaches faculty review and waits in SQLite. When a reviewer makes a decision, FlowPilot resumes the same run from the correct branch. It records the decision, updates the application, sends an in-app notification and keeps the execution history. If the leave exceeds three days, an HOD review adds a second pause.

**1:25–1:48** — As the request comes in, Application Intelligence checks completeness and shows a predicted priority separately from an interpretable score. A missing document can be corrected and reanalyzed. A faculty member stays responsible for the decision.

**1:48–2:00** — The same editor and interpreter handle purchases, memberships, event registration and document verification. FlowPilot makes it possible to change the process and still know exactly which version ran.

## Five-minute demo

Before the presentation, run the API, Vite and delay worker. Train and seed the model. Prepare separate administrator, student and faculty sessions. Use a small non-sensitive sample PDF for an upload. Try the Gemini prompt with your key before the session. Keep the Student Leave Approval template ready as a clearly identified alternative.

| Time | Action and narration |
| --- | --- |
| 0:00–0:30 | Sign in as Avanthi. Show the dashboard’s execution totals and pending queue. Open **AI Builder**. |
| 0:30–1:20 | Paste the prompt below and generate. Show the generated draft and its graph in **Visual Editor**. Select the form and an approval node. Validate and publish. If Gemini is unavailable, say so and use the seeded template so the live execution demonstration continues. |
| 1:20–2:00 | Sign in as Rahul. Open the published workflow and fill the form. Use dates within a two-day window and attach the sample PDF. Submit and show the tracking ID. |
| 2:00–2:30 | Open **Track execution**. Show **Waiting for approval** and the preceding node events. |
| 2:30–3:20 | Open the request as Priya. Point out completeness, ML priority, confidence and rule-based score. Add a remark and approve. |
| 3:20–3:50 | Return to Rahul. Show the approved application, remarks and inbox. Show the completed execution and the database action and notification events. |
| 3:50–4:35 | Submit a second request without the required supporting document. Show the correction state, upload the file, resubmit and show both completeness records. |
| 4:35–5:00 | Use a prepared request to demonstrate rejection with remarks. Point out the HOD condition in the seeded version and explain how the run pauses again for long leave. |

### Prompt

> Create a student leave approval workflow named Leave approval demo. Students enter their full name, USN, department, leave reason, start date, end date and a required PDF supporting document. Configure start and end as a date range, allow incomplete intake submissions for correction, and use the leave reason as an urgency field. Add Application Analysis followed by faculty review in the CSE department. If faculty rejects, record the rejection status and send the student a rejection notification. If faculty approves and leave duration exceeds three days, send the request to a faculty reviewer in the HOD department. The last human decision determines the final approved or rejected status. Update the request, notify the student in FlowPilot and end. Save the rejection remarks in an application record.

## Judge questions

**How do you ensure the AI generates something executable?** Structured output gives the request a typed graph shape. Pydantic checks the configuration and graph rules, including reachability, branch labels, cycles, and human decisions for approval outcomes. An administrator explicitly publishes a validated version.

**What makes this different from a chatbot or an intake form?** The output is a persisted graph interpreted at runtime. It pauses for the correct reviewer, records state, resumes the selected branch, performs allowed database updates, and links the result to an audit log.

**What happens when an approval is submitted twice?** The execution advances only if its atomic transition successfully claims the current waiting node. A second submission receives a conflict, and notifications have unique delivery keys.

**Does a high priority approve an application?** Priority affects reviewer attention. Approval and rejection outcomes trace back to a matching human decision. Missing information can be corrected by the requester.

**Is 72.6% the model’s real-world accuracy?** It is the result on a held-out synthetic test set. Real deployment would require representative institution data, subgroup review, confidence calibration, policy validation and ongoing monitoring.

**What happens when Gemini is unavailable?** The editor and executable templates remain available, and existing runs continue because the interpreter uses saved workflow definitions.

**How would you scale it?** Use a managed PostgreSQL database, a dedicated worker, object storage for attachments, versioned migrations and institution sign-in. Add delivery tracking for external channels and revisit the ML model with appropriate consent and governance.

## Innovation and future scope

The same schema connects generated drafts, visual editing, form rendering and actual execution. Version snapshots protect in-flight requests, and the priority model and deterministic checks provide separate evidence for human decisions. Future work includes richer form sequences, scalable analytics, integrations with institutional systems, and evaluation on suitable real-world data.
