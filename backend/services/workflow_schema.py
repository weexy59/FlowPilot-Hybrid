from collections import defaultdict
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, ValidationError, model_validator

Key = Annotated[str, Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,79}$")]
Text = Annotated[str, Field(min_length=1, max_length=140)]
Kind = Literal["START", "FORM", "APPLICATION_ANALYSIS", "APPROVAL", "CONDITION", "ACTION", "NOTIFICATION", "DELAY", "END"]
FieldType = Literal["text", "textarea", "number", "email", "date", "select", "radio", "checkbox", "file"]


class Shape(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class FormField(Shape):
    name: Key
    label: Text
    type: FieldType = "text"
    required: StrictBool = False
    options: list[Text] = Field(default_factory=list, max_length=50)
    min: float | None = None
    max: float | None = None
    max_length: int = Field(default=2000, ge=1, le=10000)

    @model_validator(mode="after")
    def check(self):
        if self.type in ("select", "radio") and (not self.options or len(set(self.options)) != len(self.options)):
            raise ValueError("Choice fields need unique options.")
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError("Minimum cannot exceed maximum.")
        return self


class ChoiceRule(Shape):
    minimum_marks: float | None = Field(default=None, ge=0, le=100)
    minimum_semester: int | None = Field(default=None, ge=1, le=12)
    capacity: int | None = Field(default=None, ge=1, le=100000)


class WorkflowPolicy(Shape):
    category: Literal["leave", "event", "admission", "purchase", "club", "scholarship", "internship", "equipment", "grievance", "document", "general", "custom"]
    escalation_threshold: float | None = Field(default=None, ge=0, le=1e9)
    minimum_marks: float | None = Field(default=None, ge=0, le=100)
    minimum_semester: int | None = Field(default=None, ge=1, le=12)
    capacity: int | None = Field(default=None, ge=1, le=100000)
    duplicate_fields: list[Key] = Field(default_factory=list, max_length=6)
    choice_rules: dict[Text, ChoiceRule] = Field(default_factory=dict, max_length=50)
    deadline: Annotated[str, Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")] | None = None


    @model_validator(mode="after")
    def check_deadline(self):
        if self.deadline:
            date.fromisoformat(self.deadline)
        return self


class Form(Shape):
    title: Text = "Application"
    description: str = Field(default="", max_length=1000)
    fields: list[FormField] = Field(min_length=1, max_length=40)
    date_ranges: list[tuple[Key, Key]] = Field(default_factory=list, max_length=10)
    urgency_fields: list[Key] = Field(default_factory=list, max_length=10)
    category: Text = "General"
    allow_corrections: StrictBool = False
    policy: WorkflowPolicy | None = None

    @model_validator(mode="after")
    def check(self):
        fields = {field.name: field.type for field in self.fields}
        if len(fields) != len(self.fields):
            raise ValueError("Form field keys must be unique.")
        for start, end in self.date_ranges:
            if start == end or fields.get(start) != "date" or fields.get(end) != "date":
                raise ValueError("Each date range needs two distinct date fields.")
        if any(fields.get(key) not in ("text", "textarea", "select", "radio") for key in self.urgency_fields):
            raise ValueError("Urgency fields must reference text or choice fields.")
        if self.policy and any(key not in fields for key in self.policy.duplicate_fields):
            raise ValueError("Duplicate matching fields must exist on the form.")
        if self.policy and self.policy.choice_rules:
            choice_key = {"event": "event", "club": "club", "admission": "course"}.get(self.policy.category)
            choice = next((field for field in self.fields if field.name == choice_key), None)
            if not choice:
                raise ValueError("Choice-specific rules need an event, club, or course field.")
            if choice.options and any(key.casefold() not in {option.casefold() for option in choice.options} for key in self.policy.choice_rules):
                raise ValueError("Each choice rule must name an option on the form.")
        return self


class Approval(Shape):
    assigned_role: Literal["FACULTY", "HOD", "ADMIN"] = "FACULTY"
    assigned_user: Annotated[str, Field(max_length=36)] | None = None
    department: Annotated[str, Field(max_length=80)] | None = None
    instructions: str = Field(default="", max_length=1000)
    decisions: list[Literal["APPROVED", "REJECTED"]] = Field(
        default_factory=lambda: ["APPROVED", "REJECTED"], min_length=1, max_length=2
    )
    require_rejection_reason: StrictBool = True


class Condition(Shape):
    variable: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*){0,3}$", max_length=160)
    operator: Literal["equals", "not_equals", "greater_than", "less_than", "greater_or_equal", "less_or_equal", "contains", "is_empty", "is_not_empty"]
    value: str | int | float | bool | None = None


class Action(Shape):
    action: Literal["set_status", "set_record", "event_registration"]
    key: Key | None = None
    value: str | int | float | bool | None = None

    @model_validator(mode="after")
    def check(self):
        if self.action == "set_status" and self.value not in ("PENDING", "APPROVED", "REJECTED", "CONFIRMED", "WAITLISTED", "INELIGIBLE", "DUPLICATE"):
            raise ValueError("Choose a supported application status.")
        if self.action == "set_record" and not self.key:
            raise ValueError("Enter a record field key.")
        if isinstance(self.value, str) and len(self.value) > 2000:
            raise ValueError("Action values must be at most 2,000 characters.")
        return self


class Notification(Shape):
    recipient: Literal["requester", "faculty", "admin"] = "requester"
    title: Text = "Application update"
    message: str = Field(min_length=1, max_length=1500)


class Delay(Shape):
    seconds: int = Field(ge=1, le=2592000)


class End(Shape):
    status: Literal["COMPLETED", "APPROVED", "REJECTED", "CONFIRMED", "WAITLISTED", "INELIGIBLE", "DUPLICATE"] = "COMPLETED"
    message: str = Field(default="Workflow completed.", max_length=1000)


CONFIG = {
    "START": Shape, "FORM": Form, "APPLICATION_ANALYSIS": Shape,
    "APPROVAL": Approval, "CONDITION": Condition, "ACTION": Action,
    "NOTIFICATION": Notification, "DELAY": Delay, "END": End,
}


class Position(Shape):
    x: float = 0
    y: float = 0


class Node(Shape):
    id: Key
    type: Kind
    label: Text
    config: dict = Field(default_factory=dict)
    position: Position = Field(default_factory=Position)


class Edge(Shape):
    id: Key
    source: Key
    target: Key
    branch: Literal["next", "true", "false", "approved", "rejected"] = "next"


class Definition(Shape):
    name: Text
    description: str = Field(default="", max_length=2000)
    direction: Literal["horizontal", "vertical"] = "horizontal"
    nodes: list[Node] = Field(max_length=80)
    edges: list[Edge] = Field(max_length=160)


def messages(exc):
    return [".".join(map(str, error["loc"])) + ": " + error["msg"]
            for error in exc.errors(include_url=False)]


def validate(value, publish=True):
    try:
        draft = Definition.model_validate(value)
    except ValidationError as exc:
        return None, messages(exc)
    graph = draft.model_dump(mode="json")
    if not publish:
        return graph, []
    errors = []
    nodes = {node["id"]: node for node in graph["nodes"]}
    if len(nodes) != len(graph["nodes"]):
        errors.append("Node IDs must be unique.")
    edges = graph["edges"]
    if len({edge["id"] for edge in edges}) != len(edges):
        errors.append("Edge IDs must be unique.")
    start = [node["id"] for node in nodes.values() if node["type"] == "START"]
    forms = [node["id"] for node in nodes.values() if node["type"] == "FORM"]
    if len(start) != 1:
        errors.append("Add exactly one start node.")
    if len(forms) != 1:
        errors.append("Add exactly one intake form.")
    outgoing = defaultdict(list)
    for edge in edges:
        if edge["source"] not in nodes or edge["target"] not in nodes:
            errors.append(f"Edge {edge['id']} references a missing node.")
        else:
            outgoing[edge["source"]].append(edge)
    for key, node in nodes.items():
        try:
            node["config"] = CONFIG[node["type"]].model_validate(node["config"]).model_dump(mode="json")
        except ValidationError as exc:
            errors.extend(f"{node['label']} / {error}" for error in messages(exc))
        expected = {
            "END": [], "CONDITION": ["false", "true"],
        }.get(node["type"], ["next"])
        if node["type"] == "APPROVAL":
            decisions = node["config"].get("decisions", ["APPROVED", "REJECTED"])
            if isinstance(decisions, list):
                expected = sorted(str(decision).lower() for decision in decisions)
        if sorted(edge["branch"] for edge in outgoing[key]) != expected:
            errors.append(f"{node['label']} needs outgoing connections: {', '.join(expected) or 'none'}.")
    if len(start) == 1:
        visited, active = set(), set()

        def visit(key):
            if key in active:
                errors.append("Workflow connections must not contain cycles.")
            if key in visited:
                return
            visited.add(key)
            active.add(key)
            for edge in outgoing[key]:
                visit(edge["target"])
            active.remove(key)

        visit(start[0])
        if len(visited) != len(nodes):
            errors.append("Every node must be reachable from Start.")
        if not any(nodes[key]["type"] == "END" for key in visited):
            errors.append("Add a reachable end node.")
        if len(forms) == 1 and [edge["target"] for edge in outgoing[start[0]]] != forms:
            errors.append("Connect Start directly to the intake form.")
    if not errors:
        checked = set()

        def check_human_decision(key, decision):
            state = (key, decision)
            if state in checked:
                return
            checked.add(state)
            node = nodes[key]
            config = node["config"]
            outcome = config.get("status") if node["type"] == "END" else (
                config.get("value") if node["type"] == "ACTION" and config.get("action") == "set_status" else None
            )
            if node["type"] == "ACTION" and config.get("action") == "event_registration":
                form = nodes[forms[0]]["config"]
                policy = form.get("policy") or {}
                if policy.get("category") != "event" or not policy.get("capacity") or not any(
                    field["name"] == "event" and field["required"] and field["type"] in ("radio", "select") for field in form["fields"]
                ):
                    errors.append(f"{node['label']} requires an event form with a capacity and required event choices.")
                if decision != "APPROVED":
                    errors.append(f"{node['label']} requires human approval before allocating a seat.")
            if outcome in ("APPROVED", "REJECTED") and outcome != decision:
                errors.append(f"{node['label']} can set {outcome} only after a matching human decision.")
            for edge in outgoing[key]:
                if node["type"] == "CONDITION" and config["variable"] == "decision" and config["operator"] in ("equals", "not_equals"):
                    matches = decision == config["value"]
                    selected = matches if config["operator"] == "equals" else not matches
                    if edge["branch"] != str(selected).lower():
                        continue
                next_decision = edge["branch"].upper() if node["type"] == "APPROVAL" else decision
                check_human_decision(edge["target"], next_decision)

        check_human_decision(start[0], None)
    return graph, list(dict.fromkeys(errors))


def form_of(graph):
    return next(node for node in graph["nodes"] if node["type"] == "FORM")["config"]


def suggestions(graph):
    kinds = {node["type"] for node in graph["nodes"]}
    hints = []
    if "NOTIFICATION" not in kinds:
        hints.append("Consider notifying the requester when a decision is made.")
    if "APPLICATION_ANALYSIS" not in kinds:
        hints.append("Add an analysis node to branch on application intelligence.")
    for node in graph["nodes"]:
        if node["type"] == "FORM" and not any(field.get("required") for field in node["config"].get("fields", []) if isinstance(field, dict)):
            hints.append("Consider marking essential intake fields as required.")
    return hints
