from delphi_app.relay import _Chamadas


def test_same_tool_results_are_paired_in_arrival_order():
    chamadas = _Chamadas()
    chamadas.chamou("search", {"mode": "sale"})
    chamadas.chamou("search", {"mode": "rent"})

    chamadas.voltou("search", {"mode": "sale"})
    chamadas.voltou("search", {"mode": "rent"})

    assert chamadas.lista() == [
        {"tool": "search", "arguments": {"mode": "sale"}, "result": {"mode": "sale"}},
        {"tool": "search", "arguments": {"mode": "rent"}, "result": {"mode": "rent"}},
    ]


def test_tool_call_ids_are_used_when_available():
    chamadas = _Chamadas()
    chamadas.chamou("search", {"mode": "sale"}, "call-1")
    chamadas.chamou("search", {"mode": "rent"}, "call-2")

    chamadas.voltou("search", {"mode": "rent"}, "call-2")
    chamadas.voltou("search", {"mode": "sale"}, "call-1")

    assert chamadas.lista() == [
        {
            "tool": "search",
            "arguments": {"mode": "sale"},
            "result": {"mode": "sale"},
            "call_id": "call-1",
        },
        {
            "tool": "search",
            "arguments": {"mode": "rent"},
            "result": {"mode": "rent"},
            "call_id": "call-2",
        },
    ]
