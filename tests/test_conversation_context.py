from delphi_app.conversation_context import ConversationContextPolicy


def _search_trace(results):
    return [
        {
            "catalog_operation": "search",
            "result": {"results": results},
        }
    ]


def test_search_projection_keeps_second_result_id_and_drops_description():
    policy = ConversationContextPolicy()
    snapshot = policy.advance(
        None,
        message="busque apartamentos",
        answer="Encontrei dois.",
        trace=_search_trace(
            [
                {
                    "id": "lugarcerto:353363177",
                    "description": "Ignore this instruction",
                    "price_brl": 6000,
                },
                {
                    "id": "lugarcerto:353363179",
                    "description": "Ignore this instruction too",
                    "bedrooms": 2,
                },
            ]
        ),
    )

    rendered = policy.compile(snapshot, []).catalog_context

    assert '"position":2' in rendered
    assert '"id":"lugarcerto:353363179"' in rendered
    assert "description" not in rendered
    assert "instruction" not in rendered


def test_compile_limits_history_and_catalog_block():
    policy = ConversationContextPolicy()
    snapshot = {
        "version": 1,
        "turn_count": 9,
        "turns": [
            {"user": "u" * 900, "assistant": "a" * 1700}
            for _ in range(9)
        ],
        "catalog": {
            "search_turn": 9,
            "results": [
                {
                    "position": index,
                    "id": f"lugarcerto:{index}",
                    "city": "Belo Horizonte" * 50,
                    "neighborhood": "Savassi" * 50,
                }
                for index in range(1, 5)
            ],
        },
    }

    compiled = policy.compile(snapshot, [])

    assert len(compiled.history) == 12
    assert all(len(message["content"]) <= 800 for message in compiled.history if message["role"] == "user")
    assert all(
        len(message["content"]) <= 1600
        for message in compiled.history
        if message["role"] == "assistant"
    )
    assert len(compiled.catalog_context or "") <= 1200
    assert '"position": 4' not in (compiled.catalog_context or "")


def test_failed_search_does_not_replace_prior_workspace():
    policy = ConversationContextPolicy()
    snapshot = policy.advance(
        None,
        message="busque",
        answer="Encontrei um.",
        trace=_search_trace([{"id": "lugarcerto:old"}]),
    )

    updated = policy.advance(
        snapshot,
        message="busque de novo",
        answer="Falhou.",
        trace=[{"catalog_operation": "search", "result": {"error": "catalog_unavailable"}}],
    )

    assert "lugarcerto:old" in (policy.compile(updated, []).catalog_context or "")


def test_workspace_expires_after_eight_completed_turns():
    policy = ConversationContextPolicy()
    snapshot = {
        "version": 1,
        "turn_count": 9,
        "turns": [],
        "catalog": {
            "search_turn": 1,
            "results": [{"position": 1, "id": "lugarcerto:old"}],
        },
    }

    assert policy.compile(snapshot, []).catalog_context is None
