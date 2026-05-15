from app.models.message import MessageRole
from app.services.chat.history import (
    build_conversation_messages_for_llm,
    trim_conversation_messages,
)


def test_trim_conversation_messages_keeps_recent():
    messages = [
        {"role": "user", "content": f"msg-{i}"} for i in range(10)
    ]
    out = trim_conversation_messages(messages, max_messages=3, max_chars=10_000)
    assert len(out) == 3
    assert out[0]["content"] == "msg-7"


def test_trim_conversation_messages_respects_char_budget():
    messages = [
        {"role": "user", "content": "a" * 100},
        {"role": "assistant", "content": "b" * 100},
        {"role": "user", "content": "court"},
    ]
    out = trim_conversation_messages(messages, max_messages=50, max_chars=150)
    assert out[-1]["content"] == "court"
    assert sum(len(m["content"]) for m in out) <= 150


def test_build_conversation_messages_disabled_returns_last_user_only():
    class _Msg:
        def __init__(self, role: MessageRole, content: str) -> None:
            self.role = role
            self.content = content

    db = [
        _Msg(MessageRole.user, "première question"),
        _Msg(MessageRole.assistant, "première réponse"),
        _Msg(MessageRole.user, "deuxième question"),
    ]
    out = build_conversation_messages_for_llm(
        db,  # type: ignore[arg-type]
        enabled=False,
        max_messages=50,
        max_chars=10_000,
    )
    assert len(out) == 1
    assert out[0]["role"] == "user"
    assert out[0]["content"] == "deuxième question"


def test_build_conversation_messages_enabled_includes_prior_turns():
    class _Msg:
        def __init__(self, role: MessageRole, content: str) -> None:
            self.role = role
            self.content = content

    db = [
        _Msg(MessageRole.user, "Q1"),
        _Msg(MessageRole.assistant, "R1"),
        _Msg(MessageRole.user, "Q2"),
    ]
    out = build_conversation_messages_for_llm(
        db,  # type: ignore[arg-type]
        enabled=True,
        max_messages=50,
        max_chars=10_000,
    )
    assert len(out) == 3
    assert out[0]["content"] == "Q1"
    assert out[-1]["content"] == "Q2"
