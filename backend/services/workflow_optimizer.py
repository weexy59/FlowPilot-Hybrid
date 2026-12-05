from collections import Counter, defaultdict
from copy import deepcopy

from pydantic import ValidationError

from ..extensions import db
from ..models import Approval, WorkflowExecution
from .workflow_engine import approvers
from .workflow_schema import Approval as ApprovalConfig, validate


def optimize(definition, workflow_id=None):
    draft, shape_errors = validate(definition, publish=False)
    if shape_errors:
        return {"issues": [{"code": "INVALID_SHAPE", "message": message} for message in shape_errors],
                "proposal": None, "validation": {"valid": False, "errors": shape_errors}}
    _, errors = validate(draft)
    issues = [{"code": "GRAPH_VALIDATION", "message": message} for message in errors]
    candidate = deepcopy(draft)
    nodes, edges = candidate["nodes"], candidate["edges"]
    by_id = {node["id"]: node for node in nodes}
    roots = [node["id"] for node in nodes if node["type"] == "START"]
    ends = [node for node in nodes if node["type"] == "END"]
    approvals = [node for node in nodes if node["type"] == "APPROVAL"]
    outputs = defaultdict(list)
    for edge in edges:
        outputs[edge["source"]].append(edge)

    def report(code, message, node=None):
        issues.append({"code": code, "message": message, "node_id": node})

    def add_link(source, target, branch="next"):
        identifier = f"opt_edge_{len(edges)}"
        used = {edge["id"] for edge in edges}
        while identifier in used:
            identifier += "_x"
        edges.append({"id": identifier, "source": source, "target": target, "branch": branch})

    def add_node(key, kind, label, position, config):
        while key in by_id:
            key += "_x"
        node = {"id": key, "type": kind, "label": label, "position": position, "config": config}
        by_id[key] = node
        nodes.append(node)
        return key

    if len(roots) == 1:
        reachable, pending = set(), list(roots)
        while pending:
            key = pending.pop()
            if key in reachable:
                continue
            reachable.add(key)
            pending.extend(edge["target"] for edge in outputs[key] if edge["target"] in by_id)
        for node in nodes:
            if node["id"] not in reachable:
                report("UNREACHABLE", f"{node['label']} is outside the executable path.", node["id"])
    if not approvals:
        report("NO_REVIEW", "There is no human approval stage. Add a reviewer if this process requires sign-off.")
    if len(nodes) >= 18 or len(edges) >= 25:
        report("COMPLEXITY", "Review the length and branches of this workflow. Combine steps only where their responsibilities match.")
    repeated = Counter((node["type"], node["label"].casefold()) for node in nodes)
    for (kind, label), count in repeated.items():
        if count > 1:
            report("DUPLICATE_STAGE", f"{count} {kind.lower()} stages use the name {label}. Check whether their roles overlap.")
    for item in approvals:
        config = item["config"]
        stage = item["id"]
        try:
            assignment = ApprovalConfig.model_validate(config).model_dump()
        except ValidationError:
            assignment = None
        if assignment and not approvers(assignment):
            report("UNASSIGNED", f"{item['label']} has no active reviewer.", stage)
        decisions = config.get("decisions", ["APPROVED", "REJECTED"])
        if not isinstance(decisions, list):
            decisions = []
        if "REJECTED" not in decisions:
            report("REJECTION_DISABLED", f"{item['label']} allows approval only. Confirm this matches the policy.", stage)
        elif not any(edge["branch"] == "rejected" for edge in outputs[stage]):
            report("MISSING_REJECTION", f"{item['label']} has no rejection route.", stage)
            if ends:
                add_link(stage, ends[0]["id"], "rejected")
        for link in outputs[stage]:
            target = by_id.get(link["target"])
            if target and target["type"] == "APPROVAL" and all(
                config.get(key) == target["config"].get(key) for key in ("assigned_role", "assigned_user", "department")
            ):
                report("REDUNDANT_APPROVAL", f"{item['label']} and {target['label']} are consecutive and share the same assignment.", stage)
    for item in nodes:
        if item["type"] == "CONDITION":
            for branch in {"true", "false"} - {edge["branch"] for edge in outputs[item["id"]]}:
                report("MISSING_BRANCH", f"{item['label']} is missing its {branch} transition.", item["id"])
    form = next((node["config"] for node in nodes if node["type"] == "FORM"), {})
    policy = form.get("policy") or {}
    category = policy.get("category") if isinstance(policy, dict) else None
    threshold = policy.get("escalation_threshold") if isinstance(policy, dict) else None
    variable = {"leave": "duration_days", "purchase": "policy.amount"}.get(category)
    if variable and threshold is not None and not any(
        item["type"] == "CONDITION" and item["config"].get("variable") == variable for item in nodes
    ):
        report("MISSING_ESCALATION", "The configured threshold has no escalation branch.")
        if len(approvals) == 1:
            review = approvals[0]["id"]
            approved = next((edge for edge in edges if edge["source"] == review and edge["branch"] == "approved"), None)
            rejected = next((edge for edge in edges if edge["source"] == review and edge["branch"] == "rejected"), None)
            if approved and rejected:
                original = approved["target"]
                position = {"x": approvals[0]["position"]["x"] + 240, "y": approvals[0]["position"]["y"] + 110}
                fork = add_node("opt_threshold", "CONDITION", "Check escalation threshold", position,
                                {"variable": variable, "operator": "greater_than", "value": threshold})
                extra = add_node("opt_reviewer", "APPROVAL", "Escalation review", {**position, "x": position["x"] + 220},
                                 {"assigned_role": "FACULTY" if category == "leave" else "ADMIN",
                                  "department": "HOD" if category == "leave" else None})
                approved["target"] = fork
                add_link(fork, original, "false")
                add_link(fork, extra, "true")
                add_link(extra, original, "approved")
                add_link(extra, rejected["target"], "rejected")
    if not any(node["type"] == "NOTIFICATION" for node in nodes):
        report("NO_NOTIFICATION", "Add an in-app update before completion if requesters need the outcome.")
        for end in ends:
            incoming = [edge for edge in edges if edge["target"] == end["id"]]
            if incoming and len(nodes) < 80:
                key = add_node("opt_notice", "NOTIFICATION", "Notify requester",
                               {"x": end["position"]["x"] - 230, "y": end["position"]["y"] - 60},
                               {"message": "Your workflow reached its final step. Open your application to review the outcome."})
                for edge in incoming:
                    edge["target"] = key
                add_link(key, end["id"])
    if workflow_id:
        from ..models import now
        from datetime import timedelta
        cutoff = now() - timedelta(days=2)
        waiting = db.session.execute(db.select(Approval.node_id, db.func.count())
            .join(WorkflowExecution, WorkflowExecution.id == Approval.execution_id)
            .where(WorkflowExecution.workflow_id == workflow_id, Approval.decision == "PENDING", Approval.created_at <= cutoff)
            .group_by(Approval.node_id)).all()
        for stage, count in waiting:
            report("BOTTLENECK", f"{count} approvals at this stage have waited at least two days.", stage)
    optimized, proposal_errors = validate(candidate)
    return {"issues": issues, "proposal": optimized if candidate != draft and not proposal_errors else None,
            "validation": {"valid": not errors, "errors": errors, "proposal_errors": proposal_errors}}
