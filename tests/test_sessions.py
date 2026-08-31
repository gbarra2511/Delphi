import json
from pathlib import Path

import pytest

from delphi_app.sessions import SessionStore


def test_append_turn_creates_file(tmp_path: Path):
    store = SessionStore(tmp_path)
    store.append_turn("s1", {"message": "oi", "targets": ["a"], "responses": {}})

    assert (tmp_path / "s1.json").exists()
    assert len(store.load("s1")) == 1


def test_append_turn_accumulates(tmp_path: Path):
    store = SessionStore(tmp_path)
    store.append_turn("s1", {"message": "primeira"})
    store.append_turn("s1", {"message": "segunda"})

    turns = store.load("s1")
    assert [t["message"] for t in turns] == ["primeira", "segunda"]


def test_load_unknown_session_returns_empty(tmp_path: Path):
    assert SessionStore(tmp_path).load("nao_existe") == []


def test_turn_record_keeps_tool_trace(tmp_path: Path):
    """A sessao persistida inclui o trace de ferramentas."""
    store = SessionStore(tmp_path)
    store.append_turn(
        "s1",
        {
            "message": "busque imoveis",
            "targets": ["a", "b"],
            "seed": 42,
            "responses": {
                "a": {
                    "text": "Encontrei 3.",
                    "timings": {"tokens_per_second": 42.0},
                    "tool_trace": [
                        {
                            "tool": "searchPlans",
                            "arguments": {"nome": "SP"},
                            "result": {"total": 3},
                        }
                    ],
                }
            },
        },
    )
    turn = store.load("s1")[0]
    assert turn["responses"]["a"]["tool_trace"][0]["tool"] == "searchPlans"
    assert turn["seed"] == 42


def test_session_id_with_path_separator_is_rejected(tmp_path: Path):
    """Impede escrita fora do diretorio de sessoes."""
    store = SessionStore(tmp_path)
    with pytest.raises(ValueError, match="invalido"):
        store.append_turn("../fora", {"message": "x"})


def test_written_file_is_valid_json(tmp_path: Path):
    store = SessionStore(tmp_path)
    store.append_turn("s1", {"message": "acentuação e emoji 🙌"})
    raw = json.loads((tmp_path / "s1.json").read_text(encoding="utf-8"))
    assert raw[0]["message"] == "acentuação e emoji 🙌"


def test_context_sidecar_is_loaded_without_reading_audit_turns(tmp_path: Path):
    store = SessionStore(tmp_path)
    store.append_turn("s1", {"message": "audit"})
    snapshot = {"version": 1, "turn_count": 1, "turns": [], "catalog": None}

    store.save_context("s1", snapshot)

    assert store.load_context("s1") == snapshot
    assert (tmp_path / "s1.context.json").exists()


def test_invalid_context_sidecar_is_safe_empty_context(tmp_path: Path):
    store = SessionStore(tmp_path)
    (tmp_path / "s1.context.json").write_text("{broken", encoding="utf-8")

    assert store.load_context("s1") is None


def test_context_sidecar_reuses_safe_session_id_validation(tmp_path: Path):
    store = SessionStore(tmp_path)
    with pytest.raises(ValueError, match="invalido"):
        store.save_context("../fora", {"version": 1})
