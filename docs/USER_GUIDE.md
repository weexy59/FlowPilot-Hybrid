# FlowPilot operating guide

Start with a seeded leave request to see the full lifecycle. Then build a workflow, simulate both decision paths, and publish a version that a student can submit. This guide also covers reviewer assignment, dashboards, Groq, and recovery when a run stops.

## 1. Open the app and sign in

Open [FlowPilot](http://127.0.0.1:5173/) and select **Log in**. Choose your assigned role under **Login as**, then enter your account email and password. If you can sign in, continue to the walkthrough. If you just extracted the ZIP or the site is unavailable, follow [Start FlowPilot locally](#10-start-flowpilot-locally).

The seeded accounts all use the development password `FlowPilot-demo-2026`.

| Sign in as | Demo email | Use this account to |
| --- | --- | --- |
| Administrator | `admin@flowpilot.test` | Create and publish workflows, inspect all runs and approvals, manage users, and open analytics |
| Student | `student@flowpilot.test` | Submit forms as Rahul Sharma, correct submissions, track requests, and read notifications |
| Faculty reviewer | `faculty@flowpilot.test` | Review assigned requests as Priya Menon from CSE |
| HOD reviewer | `hod@flowpilot.test` | Review escalated leave requests as Meera Iyer, the CSE Head of Department |

Use the app in separate browser profiles or a normal and a private window to keep roles open side by side. To rotate through roles in one window, select **Sign out** at the bottom of the sidebar and sign in again. On a small screen, open the sidebar with the menu button in the top bar.

## 2. Walk through a complete request

### Submit a two day leave request as Rahul

1. Sign in as **Student**. Open **Available Workflows** and select **Start application** on **Student Leave Approval**.
2. Enter `Rahul Sharma` for the name, `1BM24CS001` for the USN, and select **CSE**. Enter a short sample reason such as `Appointment`.
3. Choose tomorrow as the start date and the next day as the end date. Upload a small sample PDF, PNG, or JPEG. The file limit is 1 MB. To make a sample PDF on macOS, type a generic sentence in TextEdit, choose **File → Print**, then save as PDF from the print dialog.
4. Select **Submit application**. Copy the tracking ID from the application page. Select **Track execution** and confirm that the run is **Waiting for approval** at **Faculty review**.

### Decide as Priya

1. Sign in as **Faculty reviewer**. Open **Pending Approvals**. Find the new Student Leave Approval request from Rahul, using the received time to distinguish it from the preloaded request. Select **Open**.
2. In **Submitted information**, confirm the dates and file. In **Application intelligence**, check completeness, predicted priority, and manual-review flags. Read **Previous stages** when an application has already been reviewed.
3. Enter a remark such as `Approved for the requested dates` and select **Approve**. Confirm that the approval is recorded.
4. Return to Rahul. Open **My Applications**, open the request, and check for **Approved** and Priya’s remark. Open **Notifications** to see the update. Select **Mark read** to clear its unread state.
5. As the administrator, open **Executions** and select the run. Check **Execution log** and **Node progress** for form processing, the saved decision, the selected branch, the status update, and completion.

## 3. Explore corrections and decision branches

Each exercise starts with a new submission. Use different dates or a different sample reason where practical so you can find each request easily.

| Exercise | What to do | What you should see |
| --- | --- | --- |
| Reject a request | Submit another two-day leave request. As Priya, open it, enter a rejection reason, and select **Reject**. | Rahul sees **Rejected**, the reason, and an in-app notification. The execution completes on its rejection branch. |
| Escalate to HOD | Submit a request for four calendar days. For example, if the start date is the 10th, use the 13th as the end date. Approve it as Priya, then sign in as Meera and open **Pending Approvals**. | The run pauses at **HOD review** after Priya approves. Meera’s decision completes the review. Leave duration counts both the start and end dates. |
| Correct an incomplete request | Submit the leave form with valid dates and leave the supporting document blank. Open the resulting application as Rahul, attach the file, and select **Resubmit application**. | The run initially waits for input. After resubmission, **Completeness history** shows both checks and the run moves to faculty review. |
| Confirm a seat or waitlist an attendee | As Rahul, submit **Event Registration and Waitlist**. As an eligible faculty member, approve one request and reject another with a reason. | The registration outcomes are **Confirmed** and **Waitlisted**, respectively. |
| Filter and revisit review decisions | As Priya, use **Review priority** on **Pending Approvals**. Open **Approval History** to filter reviewed requests by decision. | The queue narrows to the selected priority or review flag. The history shows prior decisions and remarks. |

**My Applications** covers current and past submissions. **Application History** focuses on runs that have completed, failed, or been cancelled. In both views, the application status describes the requester’s outcome. The execution status describes where the engine is in the workflow.

## 4. Create, edit, and publish workflows

### Start with a template

1. Sign in as **Administrator** and open **Templates**. Select **Use template** on **Purchase Request and Approval**. This opens a new draft in the visual editor.
2. Click a blank region of the canvas to open **Workflow settings**. Rename the copy to something distinctive, such as `Lab Equipment Request`, and edit its description.
3. Select the **Faculty review** node. Under **Node properties**, choose an **Assigned role**, optionally select an **Assigned user** or enter an **Assigned department or group**, and edit the review instructions. For a first test, assign Priya directly.
4. Select **Validate** and fix any errors. Select **Save draft** when you want to keep the draft for later, or **Publish** when it is ready for student submissions.
5. Sign in as Rahul and locate **Lab Equipment Request** in **Available Workflows**. Submit the new form and review it with the assigned account.

The template library also includes **Student Club Membership Approval** and **Document Verification Request**. To explore either one, select **Use template** and publish the new copy. The fresh demo seed also creates draft workflows for those two processes. You can publish the existing drafts from **Workflows**.

### Build a workflow from scratch

1. Open **Visual Editor** from the administrator sidebar, or select **New workflow** in **Workflows**. Name it `Workshop Interest Form`.
2. The editor starts with a **Start** node. Click **Intake form** in the Node library, or drag it onto the canvas. Select the form node. Open the existing field entry, or use **Add field**. For this exercise, configure a required text field with key `name` and label `Full name`. Add a second field with key `workshop`, type **Select**, and options `Robotics, Photography`.
3. Add a **Notification** and an **End** node. Set the notification recipient to **Requester**, give it a title, and enter the message `Thanks, {{data.name}}. We received your interest in {{data.workshop}}.`
4. Drag from one node’s output handle to the next node’s input handle. Connect **Start → Intake form → Notification → End**. Inputs appear on the left and outputs on the right in a horizontal layout. In a vertical layout, inputs are above the nodes and outputs below them.
5. Use **Arrange nodes** to tidy the layout. Drag nodes to reposition them. Select a link to open **Connection** and use **Delete connection** to replace it. Select a node and use **Delete node** to remove it. **Undo**, **Redo**, the zoom controls, and the minimap let you inspect and revise the graph.
6. Select **Validate**. A publishable graph needs one Start, one intake form directly after it, at least one reachable End, and a route to every node without cycles. Connect each enabled output on an Approval or Condition node. Fix any reported errors.
7. Select **Simulate** and enter `{"name":"Rahul Sharma","workshop":"Robotics"}` in **Sample answers (JSON)**. Select **Run simulation**. Check that the trace reaches End and the application status is **Completed**.
8. Select **Publish**, then submit the form as Rahul. Check that the named notification appears in Rahul’s inbox.

### Node reference

| Node | How to configure and connect it |
| --- | --- |
| **Start** | Connect its output directly to the intake form. |
| **Intake form** | Set title, description, category, ordered fields, field types, and required fields. Enter choice options separated by commas. For a date range, enter the field keys in the form `start_date:end_date`. Use **Urgency field keys** to select relevant text or choice fields for priority analysis. Turn on **Allow incomplete submissions for correction** to let the student add missing information after the first submission. |
| **Application analysis** | Add this node when you want the analysis step visible in the graph and execution log. Use a Condition node to read available results such as `analysis.predicted_priority`, `analysis.rule_priority`, or `analysis.priority_score`. The intake step already performs an analysis. |
| **Approval** | Set who can review and which decisions are available. Connect each enabled **Approved** or **Rejected** output. Select **Require a rejection reason** when reviewers need to record one. |
| **Condition** | Enter a context variable, choose an operator and comparison type, and connect **True** and **False**. To escalate longer leave, use `duration_days`, **Greater than**, and the number `3`. Use **Is empty** or **Is not empty** for presence checks. |
| **Database action** | Use **Set status** to update the application outcome, or **Set record** to write an application record field. A record value can reference a variable such as `{{remarks}}`. **Approved** and **Rejected** statuses require matching human decisions earlier in the path. |
| **Notification** | Choose **Requester**, **Faculty**, or **Admin**. Enter a title and text. The message can use saved values such as `{{status}}` and `{{data.name}}`. Place the notification after any status update it should display. Use **Draft with Groq** after configuring a key. |
| **Delay** | Enter a number of seconds and connect the next step. The runtime saves the resume time and the worker continues the run after it is due. |
| **End** | Enter a completion message and, where appropriate, a final application status. A completed run may retain an outcome such as Approved, Rejected, Confirmed, or Waitlisted. |

### Simulate an approval path

Open **Simulate** on the **Purchase Request and Approval** template or a copy that uses its original intake fields. Paste the sample answers below.

```json
{
  "item": "Lab projector cable",
  "cost": 25,
  "reason": "Replace the cable before the next workshop."
}
```

1. Leave **Faculty review** on **Pause for review** and run the simulation. The trace should stop at approval.
2. Choose **Approved** for **Faculty review** and run again. Repeat with **Rejected**. Compare the action, notification, and completion steps.
3. For file fields, attach sample files using the upload controls in the simulation dialog. Simulations display a trace without sending notifications or saving an application. To test a timed delay, publish a test workflow and submit it as a student while the worker is running.

### Manage drafts and versions

- **Find workflows.** In **Workflows**, search by name or description and use **Published**, **Drafts**, **Archived**, or **My workflows** to narrow the list. Student search covers published forms.
- **Duplicate.** Select the copy icon on a workflow card. A new draft opens for experimentation.
- **Compare versions.** Open a saved workflow. Select **Version history** in the editor toolbar, then choose a **Base version** and a **Compare version**. Inspect the added, removed, and modified nodes and edges.
- **Save as a template.** Save your changes and select the book icon labeled **Save as template**. Enter a unique name and a category.
- **Publish an update.** Edit a published workflow and save a draft version. When it is ready, select **Publish**. New applications use that published version. In-progress runs continue using the snapshot they started with.
- **Archive.** Select the archive icon on the workflow card and confirm. The workflow stops accepting new applications. Existing runs can continue. To reuse an archived workflow, duplicate it and publish the new draft.

## 5. Generate workflows with local intelligence

In **AI Builder**, enter a supported workflow description and select **Generate workflow**. The app identifies the category, composes a graph and saves it as a draft. Choose a category explicitly if an ambiguous request needs clarification. Select **Review in visual editor** to inspect the generated graph, or **Optimize draft** to preview a validated local improvement. Groq is optional for supported generation. See the [hybrid setup guide](SETUP_GUIDE.md) for the complete offline walkthrough.

### Use Groq fallback

Set `GROQ_API_KEY` in the root `.env` file on your machine and restart the Flask terminal. Set `GROQ_MODEL` there if your key needs another supported model. The local review, template, and execution exercises can be completed without a key.

### Generate a draft

1. As Administrator, open **AI Builder**. Choose an example prompt or enter your own. List the fields, who reviews, the decision branches, and what the request status and notification should be.
2. Select **Generate workflow**. Open the generated draft with **Review in visual editor**.
3. Check the actual field keys, date groups, approver assignment and branch wiring. Use **Validate** and **Simulate** before publishing, then select **Publish**.

Use this prompt for a first test.

> Build a workflow called Equipment Loan Request. Collect the requester’s full name, the equipment name, and the start and end dates as a date range. Route to faculty for approval and require a reason for rejection. After either decision, update the request status, send the requester an in-app notification, then end the workflow.

### Modify or ask about an existing workflow

1. Open a saved workflow in the editor, then select **Modify with AI**.
2. Enter a concrete change, such as `Add a 10-second delay after intake and before faculty review`. Select **Preview changes**.
3. Review the list of graph changes. Choose **Accept and save draft** to save a version or **Discard** to close the preview. Validate and publish from the editor when ready.
4. To ask a question about the current graph, use the **Workflow assistant** icon. Ask which steps run after rejection or which variables a condition can read.
5. To draft message text, select a Notification node, expand **Draft with Groq**, enter the intended audience and message, and select **Draft message**. Review the inserted text before saving.

## 6. Use application intelligence and analytics

On an approval’s details page, read the completeness result and any inconsistency flags before looking at predicted priority. Completeness is based on the selected workflow’s form fields. Synthetic data trained the classifier, and the score alongside the prediction comes from configurable rules. The reviewer uses these signals to decide what to look at first and records the decision separately.

Compare submissions and inspect the dashboards.

1. Compare a routine leave request starting several weeks from now with a request starting tomorrow that includes `Urgent appointment` in its reason. Keep both forms complete. Open the approval details and compare the indicators and explanations. Treat differences as observable model outputs. Exact priority labels can vary with the inputs and model version.
2. Open **Pending Approvals** and use **Review priority**. Try **Critical**, **High**, and **Requires manual review**. A low-confidence prediction, disagreement with the rule-based result, or a flagged application can warrant a closer look.
3. Use **Reanalyze** on an approval’s details to create a fresh analysis for the stored submission. Students can see actionable completeness feedback and its history on their own requests.
4. As Administrator, open **Analytics** for execution trends, workflow usage, failures, approval timing and bottlenecks. Select **Application intelligence** for priority and completeness distributions, categories and model evaluation. The evaluation figures refer to a held-out synthetic test set.

## 7. Monitor runs and recover failures

As Administrator, open **Executions** and filter by status. Open an execution to see its current step, workflow version, timing, execution log, and node progress. Students can use **Track execution** from a request. Faculty can use **View execution** from an approval.

| Execution status | What to do |
| --- | --- |
| **Running** | Refresh the view if you want an immediate update. The engine advances through automated steps. |
| **Waiting for input** | The student opens the original application, completes the flagged fields, and resubmits. |
| **Waiting for approval** | A reviewer who matches the step’s assignment settings opens the pending approval and records a decision. |
| **Waiting for delay** | Check the saved resume time. Start the worker on the same database if it is stopped. |
| **Completed** | Review the final application status and the recorded path. |
| **Failed** | Read the failed step and error. Resolve the cause and use **Retry step** as administrator. If Groq is configured, **Explain error** offers additional context. |
| **Cancelled** | The run has stopped. Submit a fresh application if the process should start again. |

For a safe practice exercise, use a copy of the purchase workflow. Assign its approval step to a dedicated demo faculty user and publish while that user is active. Disable the demo reviewer, then submit an application to that copy. In **Executions**, open the failed run and inspect the missing-approver error. Re-enable the reviewer, use **Retry step**, and confirm that the run moves to **Waiting for approval**. Editing and republishing the workflow affects future submissions, so retry recovery should address the existing run’s actual assignment.

To stop a waiting or failed run intentionally, open it as administrator, select **Cancel execution**, and confirm. The requester receives an update and any pending approval closes.

### Test a timed delay

1. In your **Workshop Interest Form** workflow, remove the connection from **Intake form** to **Notification**. Add a **Delay** node, set **Delay in seconds** to `30`, and connect **Intake form → Delay → Notification**.
2. Validate and publish. Submit a fresh request as Rahul and open **Track execution**. Check for **Waiting for delay** and a resume time.
3. With the worker running, refresh after the resume time. The same run should continue through the notification and report **Completed**.

## 8. Manage access

1. As Administrator, open **User Management → Add user**. Enter a name, email, temporary password, role, and the institutional department for Faculty or HOD accounts, such as `CSE`. Choose **Create user**.
2. Use **Edit** to update an existing account’s role and department together. Use **Enable** and **Disable** to manage access. A disabled or reassigned reviewer may stop matching pending workflow steps. Check the workflow assignments before making access changes.
3. For individual assignment, select the reviewer in the Approval node’s **Assigned user** list. For group assignment, leave **Any eligible reviewer** selected and specify the desired role and, optionally, department. If both an individual and department are set, they must match. A Head of Department assignment with a blank department routes to the department on the requester’s account.
4. Use **Settings** or **Profile** to check the role and department of the account signed in. New accounts created from the public registration screen receive the Student role.

## 9. Troubleshoot common problems

| Symptom | What to check |
| --- | --- |
| Browser cannot open FlowPilot | Start Vite and open the exact URL it prints. The default is port `5173`. |
| Site loads, but sign-in or API requests fail | Check [API health](http://127.0.0.1:5001/api/health). Start Flask on `5001` and retry. |
| Demo sign-in fails | Run the demo seed command against the same database as the Flask process. Check which account is active in the current browser window. |
| Student cannot find a workflow | Open the saved version as administrator and check its published status. Use the student’s **Available Workflows** search. |
| Form was changed while open | Reopen the published workflow so the form loads the current version, then enter and submit the answers. |
| Reviewer cannot find a request | Check the reported execution status, then compare the approval assignment with the reviewer’s role and department. Clear the priority filter and identify the request by received time. |
| Publish reports a graph error | Check the Start-to-form connection, the required node settings, and all enabled Approval and Condition branches. Run **Validate** again after reconnecting. |
| Duplicate approval or state conflict | Refresh the approval detail before attempting another action. Another eligible reviewer may already have decided the step. |
| File rejected | Use an actual PDF, PNG, or JPEG of up to 1 MB. A renamed file still needs to match the supported format. |
| Delay remains waiting | Check the resume time and that the worker and API use the same `DATABASE_URL`. Run the worker with `--once` for a single pass over due records. |
| ML prediction says unavailable | Register the included model with `train-priority --reuse` or train a new copy. The workflow can continue using the rule-based review information. |
| Groq says unavailable | Check `GROQ_API_KEY` and `GROQ_MODEL` in the backend `.env`, then restart Flask. Review model availability in the Groq Console if the request still fails. |

## 10. Start FlowPilot locally

Run these commands from the extracted **FlowPilot** directory, the folder containing `README.md`, `backend/`, and `frontend/`. The commands below use macOS or a POSIX-style shell. The project was verified with Python 3.13 and Node 24.

### Install dependencies and create local settings

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
npm --prefix frontend ci
```

For a fresh checkout, generate the local JWT signing secret. This also makes the frontend settings file. Existing local settings are preserved.

```bash
.venv/bin/python - <<'PY'
from pathlib import Path
from secrets import token_urlsafe

backend = Path(".env")
if not backend.exists():
    sample = Path(".env.example").read_text()
    backend.write_text(sample.replace("JWT_SECRET_KEY=\n", f"JWT_SECRET_KEY={token_urlsafe(48)}\n"))
    backend.chmod(0o600)

frontend = Path("frontend/.env.local")
if not frontend.exists():
    frontend.write_text(Path("frontend/.env.example").read_text())
PY
```

### Initialize the demo database

```bash
.venv/bin/flask --app backend.app init-db
.venv/bin/flask --app backend.app train-priority --reuse
DEMO_SEED=true .venv/bin/flask --app backend.app seed-demo
```

The ZIP includes the synthetic model. For a source checkout without the model artifacts, run `.venv/bin/flask --app backend.app train-priority` instead of the `--reuse` command. The seed adds accounts, templates, workflows, and sample requests to the configured local database.

To practice with a separate SQLite database, set `DATABASE_URL=sqlite:///flowpilot-practice.sqlite` in the root `.env`, run the initialization steps, and restart the Flask server and worker. The original database is still available by returning the setting to `sqlite:///flowpilot.sqlite`.

### Run the services

Open separate terminals at the project root for Flask and Vite. Open a third terminal for the worker when using Delay nodes.

```bash
# Terminal 1
.venv/bin/flask --app backend.app run --port 5001
```

```bash
# Terminal 2
npm --prefix frontend run dev -- --host 127.0.0.1
```

```bash
# Terminal 3
.venv/bin/flask --app backend.app worker
```

Open [FlowPilot](http://127.0.0.1:5173/) and log in. To stop a service, press Ctrl+C in its terminal. The SQLite database persists across restarts.

On Windows PowerShell, use `py -3.13 -m venv .venv`, use `.\.venv\Scripts\python.exe` and `.\.venv\Scripts\flask.exe` for the Python commands, and set the demo flag with `$env:DEMO_SEED = "true"` before seeding. For the local settings, copy `.env.example` to `.env` and `frontend/.env.example` to `frontend/.env.local` if they do not exist, then set `JWT_SECRET_KEY` using a random value generated by `.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"`.

## 11. Test the API and prepare a demo

- **Postman.** Import [the local demo collection](FlowPilot.postman_collection.json). With the demo API running, run **Health**, each sign-in request, and the remaining requests in collection order. The scripts save local tokens and record IDs as collection variables. The purchase scenario submits a real demo application, approves it and reads the execution logs and notifications.
- **Automated verification.** From the project root, run `.venv/bin/python -m pytest backend/tests -q` and `npm --prefix frontend run build`. For Playwright setup and browser tests, follow [the testing section of the README](../README.md#testing). Use a demo database for browser tests because the tests submit and decide requests.
- **Hackathon demo.** Use [the hackathon guide](HACKATHON.md) for the pitch, sample Groq prompt, live walkthrough, and judge questions. Start with a fresh practice database if you want the seeded approvals available at the start.
- **Deployment.** Use [the README deployment section](../README.md#deployment) to configure the Flask API, a persistent database, the worker when needed, and the Vite frontend. For a hosted environment, create the first real administrator with `flask --app backend.app create-admin` after database initialization and use deployment-specific secrets.
