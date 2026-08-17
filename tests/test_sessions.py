import json
from pathlib import Path

import pytest

from morada_arena.sessions import SessionStore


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
                            "tool": "searchProperties",
                            "arguments": {"cidade": "SP"},
                            "result": {"total": 3},
                        }
                    ],
                }
            },
        },
    )
    turn = store.load("s1")[0]
    assert turn["responses"]["a"]["tool_trace"][0]["tool"] == "searchProperties"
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
