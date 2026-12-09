"""Review validation distinguishes historical notes from task decisions."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "tests/scripts")]
from validate_coordination_files import REVIEW_REQUIRED_LABELS, validate_review_file
from coordination_runtime.state_controller import StateError
from test_parallel_runtime import card, system


def review(tmp_path, metadata, body=""):
    path = tmp_path / "review.md"
    labels = sorted(label for label in REVIEW_REQUIRED_LABELS if label != "- Decision:")
    header = "\n".join(label + " example" for label in labels if label.startswith("- "))
    sections = "\n".join(label + "\nEvidence." for label in labels if label.startswith("## "))
    path.write_text("# Review\n" + header + "\n" + metadata + "\n" + sections + "\n" + body, encoding="utf-8")
    return validate_review_file(path)


@pytest.mark.parametrize("decision", ["accepted", "needs_fix", "reassign", "rejected"])
def test_formal_decision_is_valid(tmp_path, decision):
    assert review(tmp_path, "- Decision: " + decision) == []


@pytest.mark.parametrize("metadata", [
    "",
    "  - Decision: accepted",
    "- Decision: unknown",
    "- Decision: Accepted",
    "- Decision: accepted ",
    "- Decision:\taccepted",
    "- Decision: accepted\n- Decision: rejected",
    "- Review Type: unknown\n- Decision: accepted",
    "- Review Type: historical-functional\n- Review Type: historical-functional",
    "- Review Type: historical-functional\n- Decision: accepted",
])
def test_bad_or_conflicting_metadata_is_refused(tmp_path, metadata):
    assert review(tmp_path, metadata)


def test_explicit_historical_note_has_no_formal_decision(tmp_path):
    assert review(tmp_path, "- Review Type: historical-functional\n- Historical Result: limited review") == []


def test_historical_note_cannot_fool_local_loop_acceptance(tmp_path):
    assert review(tmp_path, "- Review Type: historical-functional", "  - Decision: accepted")


def test_local_loop_refuses_historical_note_with_indented_acceptance(tmp_path, monkeypatch):
    import local_agent_loop as loop

    done = tmp_path / "done"
    done.mkdir()
    reviews = tmp_path / "coordination/reviews"
    delivery = tmp_path / "coordination/delivery"
    reviews.mkdir(parents=True)
    delivery.mkdir(parents=True)
    labels = "\n".join(label + " example" for label in REVIEW_REQUIRED_LABELS
                       if label not in {"- Decision:", "- Task ID:", "- Reviewer:", "- Phase:"})
    (reviews / "review-dep.md").write_text(
        "# Review\n- Task ID: dep\n- Reviewer: reviewer\n- Phase: phase\n"
        "- Review Type: historical-functional\n" + labels + "\n  - Decision: accepted\n", encoding="utf-8")
    (delivery / "dep-delivery-report.md").write_text(
        "- Task ID: dep\n- Agent: owner\n- Phase: phase\n- Status: DELIVERED\n"
        "## Changed Files\n## Validation Steps Performed\n## Known Residual Risks\n"
        "## Acceptance Criteria Coverage\n", encoding="utf-8")
    monkeypatch.setattr(loop, "ROOT", tmp_path)
    monkeypatch.setattr(loop, "task_card", lambda _: (done / "dep.md", {"reviewer": "reviewer", "phase": "phase", "owner": "owner"}, ""))
    assert not loop.accepted("dep")
    import validate_coordination_files
    monkeypatch.setattr(validate_coordination_files, "validate_review_file", lambda _: [])
    assert loop.accepted("dep")  # The validator is the guard against the substring match.


@pytest.mark.parametrize("decision", ["rejected", "needs_fix", "reassign"])
def test_local_loop_refuses_nonaccepted_review_with_indented_acceptance(tmp_path, monkeypatch, decision):
    import local_agent_loop as loop

    done = tmp_path / "done"
    done.mkdir()
    reviews = tmp_path / "coordination/reviews"
    delivery = tmp_path / "coordination/delivery"
    reviews.mkdir(parents=True)
    delivery.mkdir(parents=True)
    labels = "\n".join(label + " example" for label in REVIEW_REQUIRED_LABELS
                       if label not in {"- Decision:", "- Task ID:", "- Reviewer:", "- Phase:"})
    (reviews / "review-dep.md").write_text(
        f"# Review\n- Task ID: dep\n- Reviewer: reviewer\n- Phase: phase\n- Decision: {decision}\n"
        + labels + "\n  - Decision: accepted\n", encoding="utf-8")
    (delivery / "dep-delivery-report.md").write_text(
        "- Task ID: dep\n- Agent: owner\n- Phase: phase\n- Status: DELIVERED\n"
        "## Changed Files\n## Validation Steps Performed\n## Known Residual Risks\n"
        "## Acceptance Criteria Coverage\n", encoding="utf-8")
    monkeypatch.setattr(loop, "ROOT", tmp_path)
    monkeypatch.setattr(loop, "task_card", lambda _: (done / "dep.md", {"reviewer": "reviewer", "phase": "phase", "owner": "owner"}, ""))
    assert not loop.accepted("dep")
    import validate_coordination_files
    monkeypatch.setattr(validate_coordination_files, "validate_review_file", lambda _: [])
    assert loop.accepted("dep")


def test_decision_after_metadata_does_not_authorize_formal_review(tmp_path):
    assert review(tmp_path, "", "- Decision: accepted")


@pytest.mark.parametrize("heading", ["##\tSection", "### Section", "# Section", "  ## Section", "Section\n=======", "Section\n-------"])
def test_decision_after_markdown_heading_is_not_metadata(tmp_path, heading):
    path = tmp_path / "review.md"
    labels = "\n".join(label + " example" for label in REVIEW_REQUIRED_LABELS if label != "- Decision:")
    path.write_text("# Review\n" + heading + "\n- Decision: accepted\n" + labels, encoding="utf-8")
    assert validate_review_file(path)


def test_extra_decision_after_metadata_is_rejected(tmp_path):
    assert review(tmp_path, "- Decision: accepted", "- Decision: rejected")


def test_misplaced_historical_type_is_rejected(tmp_path):
    assert review(tmp_path, "- Decision: accepted", "- Review Type: historical-functional")


def test_historical_review_cannot_satisfy_runtime_dependency(system):
    controller, _, _ = system
    dependency = controller.root / "coordination/task-board/done/dep.md"
    dependency.write_bytes(card("dep").replace(b"status: READY", b"status: DONE"))
    record = controller.root / "coordination/reviews/review-dep.md"
    record.write_text("# Review\n- Task ID: dep\n- Review Type: historical-functional\n"
                      "- Historical Result: no task decision\n")
    with pytest.raises(StateError, match="not accepted"):
        controller._dependencies({"dependencies": ["dep"]}, "task-a")
    record.write_text("# Review\n- Task ID: dep\n- Decision: accepted\n")
    assert controller._dependencies({"dependencies": ["dep"]}, "task-a") == ["dep"]
