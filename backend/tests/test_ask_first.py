from langchain_core.messages import AIMessage

from tests.test_chat import (
    FIELD_STATE,
    MINNERIYA,
    REQUIREMENTS,
    calls,
    chat,
    use_orchestrator,
)


def test_clarification_continues_on_same_thread(client, vector_store):
    _, models = use_orchestrator(
        vector_store,
        classifications=[
            {
                "question_type": "decision",
            },
            {
                "question_type": "decision",
                "field_id": MINNERIYA,
            },
            {
                "question_type": "decision",
                "problem": "leaf blast",
            },
        ],
        orchestrator=[
            calls(("save_requirements", {
                **REQUIREMENTS,
                "problem": "leaf blast",
            })),
            calls(("ask_advisory_agent", {
                "decision": "Should I spray for leaf blast?"
            })),
        ],
        advisory=[
            AIMessage(content="Check the field before spraying.")
        ],
    )

    first = chat(client, "Should I spray?")

    assert first["status"] == "needs_clarification"
    assert first["answer"] == "Which field is this about?"
    assert first["tools_called"] == []
    assert models["orchestrator"].calls == 0

    second = chat(
        client,
        "Minneriya",
        thread_id=first["thread_id"],
    )

    assert second["status"] == "needs_clarification"
    assert second["answer"] == "What problem are you experiencing?"
    assert second["thread_id"] == first["thread_id"]
    assert second["tools_called"] == []
    assert models["orchestrator"].calls == 0

    third = chat(
        client,
        "Leaf blast",
        thread_id=first["thread_id"],
    )

    assert third["status"] == "answered"
    assert third["thread_id"] == first["thread_id"]
    assert "ask_advisory_agent" in third["tools_called"]


def test_maximum_two_clarification_questions(client, vector_store):
    _, models = use_orchestrator(
        vector_store,
        classifications=[
            {"question_type": "decision"},
            {"question_type": "decision"},
            {"question_type": "decision"},
        ],
    )

    first = chat(client, "Should I spray?")

    second = chat(
        client,
        "I don't know",
        thread_id=first["thread_id"],
    )

    third = chat(
        client,
        "Not sure",
        thread_id=first["thread_id"],
    )

    assert first["status"] == "needs_clarification"
    assert second["status"] == "needs_clarification"
    assert third["status"] == "answered"
    assert third["tools_called"] == []
    assert models["orchestrator"].calls == 0


def test_saved_field_is_not_asked_again(client, vector_store):
    use_orchestrator(
        vector_store,
        classifications=[
            {
                "question_type": "field_state",
                "field_id": MINNERIYA,
            },
            {
                "question_type": "decision",
            },
        ],
        **FIELD_STATE,
    )

    first = chat(client, "Is my Minneriya field stressed?")

    assert first["status"] == "answered"

    second = chat(client, "Should I spray?")

    assert second["status"] == "needs_clarification"
    assert second["answer"] == "What problem are you experiencing?"
    assert second["tools_called"] == []


def test_knowledge_question_needs_no_clarification(client, vector_store):
    use_orchestrator(
        vector_store,
        classifications=[
            {"question_type": "knowledge"},
        ],
        orchestrator=[
            calls(("ask_knowledge_agent", {
                "question": "When is the first top dressing due?"
            })),
            AIMessage(content="The knowledge base does not say."),
        ],
        knowledge=[
            calls(("CitedAnswer", {
                "found": False,
                "sentences": [],
            })),
        ],
    )

    body = chat(client, "When is the first top dressing due?")

    assert body["status"] == "answered"
    assert body["tools_called"] == ["ask_knowledge_agent"]


def test_classifier_failure_stops_specialists(client, vector_store):
    _, models = use_orchestrator(
        vector_store,
        classifications=[],
    )

    body = chat(client, "Should I spray?")

    assert body["status"] == "answered"
    assert body["answer"] == (
        "I couldn't process your request right now. "
        "Please try again shortly."
    )
    assert body["tools_called"] == []

    assert models["orchestrator"].calls == 0
    assert models["weather"].calls == 0
    assert models["farm_context"].calls == 0
    assert models["knowledge"].calls == 0
    assert models["advisory"].calls == 0