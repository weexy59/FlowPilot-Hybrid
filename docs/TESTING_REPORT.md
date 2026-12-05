# FlowPilot hybrid testing report

## Verified application behavior

| Check | Result |
| --- | --- |
| Flask regression and hybrid suite | 39 tests passed against temporary SQLite databases. |
| Browser regression and hybrid suite | 8 Playwright tests passed in Chrome with Gemini disabled. |
| Production frontend build | Vite completed successfully. |
| Desktop and mobile check | AI Builder, AI & ML Intelligence Dashboard, and Assistant rendered at 1440px and 390px without page exceptions or horizontal overflow. |
| Existing data retention | Every pre-upgrade record ID was found after the migration across all 13 pre-existing tables. |

The Flask suite covers all twelve categories. It generates, saves, reloads, edits, publishes and executes the five primary categories. It also checks HOD routing, high-value purchase escalation, event eligibility, duplicate registration, capacity and waitlisting, and two simultaneous event reviews competing for one seat. Additional tests cover incomplete files, analysis and annotation access, workflow optimization, telemetry, and the existing form, approval, cancellation and delay behavior.

The browser suite covers local generation and optimizer preview, actual model and processing data, the database assistant, protected routes and reviewer priority overrides. It also rechecks the existing editor, approval and rejection paths, notification delivery, and document correction.

### Commands run

```bash
.venv/bin/flask --app backend.app upgrade-hybrid
.venv/bin/flask --app backend.app train-local
.venv/bin/python -m pytest backend/tests -q
npm run build --prefix frontend
FLOWPILOT_BASE_URL=http://127.0.0.1:5174 FLOWPILOT_CHROME='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' npm run test --prefix frontend
```

An administrator retraining request was also exercised against temporary storage. The API generated four model files and datasets and returned a completed training history entry. A separate browser instance loaded the saved models from disk with Gemini disabled.

## Measured synthetic holdout results

Figures come from the JSON metadata next to the trained artifacts. Precision and recall are macro averages. Class labels and counts are preserved in each model’s confusion matrix and per-class report.

| Model | Fit samples | Test samples | Accuracy | Precision | Recall | Macro F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Workflow category | 441 | 119 | 58.8% | 59.7% | 66.7% | 60.0% |
| Workflow intent | 252 | 70 | 100.0% | 100.0% | 100.0% | 100.0% |
| Priority prediction | 1260 | 270 | 70.7% | 68.5% | 69.4% | 68.7% |
| Anomaly detection | 720 | 300 | 87.3% | 80.9% | 77.7% | 79.1% |

The intent result reflects repeated synthetic instruction families across different held-out subjects. The category model has substantial room to improve on unseen phrasing. The router uses explicit category terms, configurable confidence and clarification to handle ambiguity. All evaluations describe synthetic development data.

## Provider verification

Gemini fallback was exercised using controlled provider responses for graph generation, invalid credentials, quota, and timeout. No live Gemini key was configured. Local-only, Gemini-disabled, and hybrid-with-local-routing scenarios passed without a provider request.
