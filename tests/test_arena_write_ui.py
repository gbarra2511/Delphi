import re
from pathlib import Path


SRC = Path("frontend/src/features/arena")
DIST = Path("frontend/dist")


def _built_frontend_bundle() -> str:
    index = (DIST / "index.html").read_text(encoding="utf-8")
    match = re.search(r'src="/static/(assets/index-[^"]+\.js)"', index)
    assert match is not None, "frontend/dist/index.html does not reference its bundle"
    return (DIST / match.group(1)).read_text(encoding="utf-8")


def test_arena_exposes_three_write_policies_and_an_explicit_writer():
    source = (SRC / "ArenaPage.tsx").read_text(encoding="utf-8")

    assert '["dry_run", "confirm", "automatic"]' in source
    assert 'htmlFor="arena-tool-writer"' in source
    assert 'id="arena-tool-writer"' in source
    assert "toolPolicy" in source


def test_policy_controls_and_confirmation_meet_the_touch_target_floor():
    page = (SRC / "ArenaPage.tsx").read_text(encoding="utf-8")
    trace = (SRC / "components/Arena.tsx").read_text(encoding="utf-8")

    assert "min-h-11" in page
    assert "min-h-11" in trace
    assert 'role="alert"' in trace


def test_tool_trace_pairs_by_call_id_and_keeps_textual_outcomes():
    hook = (SRC / "useArena.ts").read_text(encoding="utf-8")
    trace = (SRC / "components/Arena.tsx").read_text(encoding="utf-8")

    assert "entry.callId === ev.call_id" in hook
    assert "pending_confirmation" in trace
    assert "not_writer" in trace
    assert "toolConfirmarEscrita" in trace


def test_built_policy_panel_is_anchored_to_the_page_rail():
    """The committed bundle must not ship the sidebar-overlapping layout."""
    bundle = _built_frontend_bundle()

    assert "relative flex flex-none items-center gap-2 border-b" in bundle
    assert "absolute left-4 right-4 top-full" in bundle
    assert "absolute right-0 top-full" not in bundle
