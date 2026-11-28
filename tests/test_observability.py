from app.services import observability as obs


def test_tracing_disabled_without_keys():
    assert obs.TRACING_ENABLED is False
    assert obs.new_trace_id() is None


def test_config_still_carries_runtime_values_when_disabled():
    config = obs.langchain_config(
        trace_id=None, trace_name="chat", user_id="u1", configurable={"user_id": "u1"}
    )
    # The search tool relies on configurable.user_id even without tracing.
    assert config == {"configurable": {"user_id": "u1"}}


def test_span_and_score_are_noops():
    with obs.span("anything", trace_id="abc") as s:
        assert s is None
    obs.score("abc", "ttft_ms", 1.0)  # must not raise
    obs.flush()
