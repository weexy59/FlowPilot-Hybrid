# FlowPilot hybrid API

All routes use a bearer token issued by `POST /api/auth/login`. Requests and responses use JSON. Model management, generation, classification, optimization, and operational telemetry are administrator-only. Existing application authorization still governs record access.

| Method and endpoint | Request | Permission and result |
| --- | --- | --- |
| POST `/api/ml/classify-workflow` | `prompt` | Administrator. Returns category, intent, confidence, and ranked classifier candidates. |
| POST `/api/ml/generate-workflow` | `prompt`, optional `category` | Administrator. Creates a validated draft and returns the definition, requirements, routing source and saved workflow. |
| POST `/api/ml/optimize-workflow` | `definition` or `workflow_id` | Administrator. Returns issues, validation, and a validated proposal if available. |
| POST `/api/ml/analyze-application` | `application_id` | Administrator or scoped faculty. Saves a new analysis. |
| POST `/api/ml/predict-priority` | `application_id` | Administrator or scoped faculty. Returns saved model priority, contributing factors, rule score, and suggested action. |
| POST `/api/ml/check-completeness` | `application_id` | Administrator or scoped faculty. Returns completeness, missing fields and attachments, and validation errors. |
| POST `/api/ml/detect-anomalies` | `application_id` | Administrator or scoped faculty. Returns saved anomaly and duplicate flags. |
| POST `/api/ml/assistant` | `question`, optional `application_id` | Authenticated users. Answers only from authorized records for database questions. |
| GET `/api/ml/health` | — | Administrator. Returns mode, fallback configuration, present models, and supported categories. |
| GET `/api/ml/model-metrics` | — | Administrator. Returns actual artifact reports and recent training history. |
| GET `/api/ml/statistics` | — | Administrator. Returns processing counts, elapsed times, fallback frequency and generated workflow distribution. |
| GET `/api/ml/history` | Optional `engine`, `page`, `per_page` | Administrator. Returns paginated request metadata. |
| GET `/api/ml/workflow-issues` | — | Administrator. Lists findings on up to ten recent workflows. |
| POST `/api/ml/retrain` | — | Administrator. Retrains local estimators, saves them, and returns the training result. |
| GET/POST `/api/ml/applications/{id}/review` | POST accepts `flags_reviewed`, `priority_override`, `notes` | Administrator or scoped faculty. Reads or appends human review notes independently of model results. |

Local category IDs are `leave`, `admission`, `event`, `purchase`, `club`, `scholarship`, `internship`, `equipment`, `grievance`, `document`, `general`, and `custom`.

A generation request can include `{"prompt":"Create event registration with capacity of 25","category":"event"}`. For local results, `source` is `local`. Responses from a provider fallback use `gemini`. Each routed operation includes a request identifier. Clarification responses include a readable error and, when applicable, supported category choices. Gemini quota and timeouts return 429 and 504. Ordinary authentication and authorization errors return 401 and 403. Scoped resources can return 404 to keep inaccessible records private.

Legacy workflow, form, approval, notification, execution, and application analysis routes remain available. `/api/ai/generate-workflow`, `/api/ai/modify-workflow`, and `/api/ai/workflow-assistant` use the local-first router. The older notification-drafting route uses straightforward local templates when possible.
