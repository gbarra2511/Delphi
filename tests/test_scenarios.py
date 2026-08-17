import json
from pathlib import Path

from morada_arena.scenarios import Scenario, extract_from_dataset, load_scenarios


def test_load_scenarios_reads_file(tmp_path: Path):
    path = tmp_path / "s.json"
    path.write_text(
        json.dumps(
            [{"id": "s1", "title": "Lead com score baixo", "message": "Meu score e 445, atrapalha?"}]
        ),
        encoding="utf-8",
    )
    scenarios = load_scenarios(path)
    assert len(scenarios) == 1
    assert scenarios[0].title == "Lead com score baixo"
    assert scenarios[0].history == []


def test_load_scenarios_missing_file_returns_empty(tmp_path: Path):
    assert load_scenarios(tmp_path / "nao_existe.json") == []


def test_scenario_with_history():
    s = Scenario(
        id="s2",
        title="Continuacao",
        message="E o FGTS?",
        history=[{"role": "user", "content": "Quero financiar"}],
    )
    assert s.history[0]["content"] == "Quero financiar"


def test_extract_from_dataset_builds_scenarios(tmp_path: Path):
    """Le o schema real do dataset Morada/UFMG."""
    dataset = tmp_path / "d.jsonl"
    conversation = {
        "conversation_id": "abc-123",
        "metadata": {"message_count": 3},
        "messages": [
            {"actor": "user", "content": "Quero um apartamento em SP"},
            {"actor": "assistant", "content": "Claro! Qual faixa de preco?"},
            {"actor": "user", "content": "Ate 400 mil"},
        ],
    }
    dataset.write_text(json.dumps(conversation) + "\n", encoding="utf-8")

    scenarios = extract_from_dataset(dataset, limit=10)

    assert len(scenarios) == 1
    s = scenarios[0]
    assert s.id == "abc-123"
    assert s.message == "Ate 400 mil"
    assert s.history == [
        {"role": "user", "content": "Quero um apartamento em SP"},
        {"role": "assistant", "content": "Claro! Qual faixa de preco?"},
    ]


def test_extract_skips_system_and_function_actors(tmp_path: Path):
    dataset = tmp_path / "d.jsonl"
    conversation = {
        "conversation_id": "x",
        "messages": [
            {"actor": "system", "content": "lead criado"},
            {"actor": "function", "content": '{"name": "searchProperties"}'},
            {"actor": "user", "content": "oi"},
            {"actor": "assistant", "content": "ola"},
            {"actor": "user", "content": "quanto custa?"},
        ],
    }
    dataset.write_text(json.dumps(conversation) + "\n", encoding="utf-8")

    s = extract_from_dataset(dataset, limit=1)[0]
    assert all(m["role"] in {"user", "assistant"} for m in s.history)
    assert s.message == "quanto custa?"


def test_extract_skips_conversations_not_ending_in_user_message(tmp_path: Path):
    dataset = tmp_path / "d.jsonl"
    lines = [
        json.dumps({"conversation_id": "a", "messages": [{"actor": "assistant", "content": "so bot"}]}),
        json.dumps(
            {
                "conversation_id": "b",
                "messages": [
                    {"actor": "user", "content": "oi"},
                    {"actor": "assistant", "content": "ola"},
                    {"actor": "user", "content": "pergunta final"},
                ],
            }
        ),
    ]
    dataset.write_text("\n".join(lines) + "\n", encoding="utf-8")

    scenarios = extract_from_dataset(dataset, limit=10)
    assert [s.id for s in scenarios] == ["b"]


def test_extract_respects_limit(tmp_path: Path):
    dataset = tmp_path / "d.jsonl"
    lines = [
        json.dumps(
            {
                "conversation_id": f"c{i}",
                "messages": [
                    {"actor": "user", "content": "a"},
                    {"actor": "assistant", "content": "b"},
                    {"actor": "user", "content": "c"},
                ],
            }
        )
        for i in range(10)
    ]
    dataset.write_text("\n".join(lines) + "\n", encoding="utf-8")

    assert len(extract_from_dataset(dataset, limit=3)) == 3


def test_extract_skips_malformed_lines(tmp_path: Path):
    dataset = tmp_path / "d.jsonl"
    dataset.write_text(
        "nao-e-json\n"
        + json.dumps(
            {
                "conversation_id": "ok",
                "messages": [
                    {"actor": "user", "content": "a"},
                    {"actor": "assistant", "content": "b"},
                    {"actor": "user", "content": "c"},
                ],
            }
        )
        + "\n",
        encoding="utf-8",
    )
    assert [s.id for s in extract_from_dataset(dataset, limit=10)] == ["ok"]
