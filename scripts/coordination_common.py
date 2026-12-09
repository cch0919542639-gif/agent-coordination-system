#!/usr/bin/env python3
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
COORDINATION_DIR = ROOT / "coordination"
TASK_BOARD_DIR = COORDINATION_DIR / "task-board"
PROGRESS_DIR = COORDINATION_DIR / "progress"
DELIVERY_DIR = COORDINATION_DIR / "delivery"
REVIEWS_DIR = COORDINATION_DIR / "reviews"

ACTIVE_STATES = ("ready", "in_progress", "review", "blocked")


def review_metadata_prefix(text: str) -> str:
    first_line, separator, rest = text.partition("\n")
    return first_line + separator + re.split(
        r"(?m)^(?: {0,3}#{1,6}(?:[ \t]+|$)|[^\n]+\n {0,3}(?:=+|-+)[ \t]*$)",
        rest, maxsplit=1,
    )[0]


def review_metadata_errors(text: str) -> list[str]:
    prefix = review_metadata_prefix(text)
    types = re.findall(r"^- Review Type:[ \t]*([^\r\n]*)", text, re.MULTILINE)
    decisions = re.findall(r"^- Decision:[^\r\n]*", text, re.MULTILINE)
    prefix_types = re.findall(r"^- Review Type:[ \t]*([^\r\n]*)", prefix, re.MULTILINE)
    prefix_decisions = re.findall(r"^- Decision:[^\r\n]*", prefix, re.MULTILINE)
    errors = []
    if len(types) > 1 or types != prefix_types or (types and types[0] != "historical-functional"):
        errors.append("invalid or misplaced review type")
    if types == ["historical-functional"]:
        if decisions or "- Decision: accepted" in text:
            errors.append("historical functional review cannot contain a formal decision")
    elif len(decisions) != 1 or decisions != prefix_decisions:
        errors.append("formal review requires exactly one top-level decision in its metadata")
    elif decisions[0] not in {f"- Decision: {value}" for value in ("accepted", "needs_fix", "reassign", "rejected")}:
        errors.append(f"invalid decision line `{decisions[0]}`; use a canonical decision")
    elif decisions[0] != "- Decision: accepted" and "- Decision: accepted\n" in text:
        errors.append("non-accepted review contains an ambiguous accepted decision")
    return errors


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def parallel_marker(root: Path) -> Path:
    return Path(root) / "coordination/monitor/runtime/coordination-v2/parallel-mode.json"


def require_serial(root: Path = ROOT) -> None:
    marker = parallel_marker(root)
    if marker.exists() or marker.is_symlink():
        raise ValueError("Parallel Mode requires the coordination controller.")


def guard_shared_write(path: Path) -> None:
    path = Path(path).absolute()
    for candidate in {path, path.resolve()}:
        for parent in candidate.parents:
            if parent.name.casefold() == "coordination":
                relative = candidate.relative_to(parent)
                if relative.parts and relative.parts[0].casefold() in {"task-board", "delivery", "reviews", "progress"}:
                    require_serial(parent.parent)

def write_text(path: Path, content: str) -> None:
    guard_shared_write(path)
    path.write_text(content, encoding="utf-8", newline="\n")


def parse_front_matter(text: str) -> tuple[dict[str, object] | None, str]:
    if not text.startswith("---\n"):
        return None, text

    end = text.find("\n---\n", 4)
    if end == -1:
        return None, text

    block = text[4:end]
    body = text[end + 5 :]
    result: dict[str, object] = {}
    current_key: str | None = None

    for raw_line in block.splitlines():
        line = raw_line.rstrip()
        if not line:
            continue
        if line.startswith("  - "):
            if current_key is None:
                return None, body
            result.setdefault(current_key, [])
            value = result[current_key]
            if not isinstance(value, list):
                return None, body
            value.append(line[4:].strip())
            continue
        if re.match(r"^[A-Za-z0-9_]+:\s*\[\s*\]\s*$", line):
            key = line.split(":", 1)[0].strip()
            result[key] = []
            current_key = key
            continue
        if line.endswith(":"):
            key = line[:-1].strip()
            result[key] = []
            current_key = key
            continue
        if ":" in line:
            key, value = line.split(":", 1)
            current_key = key.strip()
            result[current_key] = value.strip()
            continue
        return None, body

    return result, body


def dump_front_matter(data: dict[str, object], body: str) -> str:
    lines = ["---"]
    for key, value in data.items():
        if isinstance(value, list):
            if not value:
                lines.append(f"{key}: []")
            else:
                lines.append(f"{key}:")
                for item in value:
                    lines.append(f"  - {item}")
        else:
            lines.append(f"{key}: {value}")
    lines.append("---")
    lines.append("")
    return "\n".join(lines) + body.lstrip("\n")


def load_task(path: Path) -> tuple[dict[str, object], str]:
    front_matter, body = parse_front_matter(read_text(path))
    if front_matter is None:
        raise ValueError(f"{path} is missing valid front matter")
    return front_matter, body


def save_task(path: Path, front_matter: dict[str, object], body: str) -> None:
    write_text(path, dump_front_matter(front_matter, body))


def find_task(task_id: str) -> tuple[Path, dict[str, object], str]:
    for state_dir in sorted(TASK_BOARD_DIR.iterdir()):
        if not state_dir.is_dir():
            continue
        for path in state_dir.glob("*.md"):
            if path.name == "README.md":
                continue
            front_matter, body = load_task(path)
            if str(front_matter.get("task_id", "")).strip() == task_id:
                return path, front_matter, body
    raise FileNotFoundError(f"task_id `{task_id}` not found in task board")


def list_tasks(states: tuple[str, ...] | None = None) -> list[tuple[Path, dict[str, object]]]:
    results: list[tuple[Path, dict[str, object]]] = []
    selected_states = states or ACTIVE_STATES
    for state in selected_states:
        state_dir = TASK_BOARD_DIR / state
        if not state_dir.exists():
            continue
        for path in sorted(state_dir.glob("*.md")):
            if path.name == "README.md":
                continue
            front_matter, _ = load_task(path)
            results.append((path, front_matter))
    return results


def move_task(path: Path, destination_state: str, front_matter: dict[str, object], body: str) -> Path:
    guard_shared_write(path)
    destination_dir = TASK_BOARD_DIR / destination_state
    destination_dir.mkdir(parents=True, exist_ok=True)
    destination_path = destination_dir / path.name
    front_matter["status"] = destination_state.upper()
    save_task(destination_path, front_matter, body)
    if path.resolve() != destination_path.resolve() and path.exists():
        path.unlink()
    return destination_path


def utc_now_string() -> str:
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M")


def progress_file_for(agent_name: str) -> Path:
    return PROGRESS_DIR / f"{agent_name}.md"


def delivery_file_for(task_id: str) -> Path:
    return DELIVERY_DIR / f"{task_id}-delivery-report.md"


def sanitize_slug(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip()).strip("-").lower()
    return slug or "incident"


def review_file_for(task_id: str) -> Path:
    return REVIEWS_DIR / f"review-{task_id}.md"
