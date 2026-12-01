from avyramusic.utils.env import load_assistant_sessions


def test_loads_primary_and_numbered_sessions_in_numeric_order():
    env = {"SESSION": " primary ", "SESSION1": " first ", "SESSION2": "second", "SESSION10": "tenth"}
    assert load_assistant_sessions(env) == ["primary", "first", "second", "tenth"]


def test_skips_empty_values_and_allows_numbered_gaps():
    env = {"SESSION": "", "SESSION1": "one", "SESSION3": "three", "SESSION4": "  "}
    assert load_assistant_sessions(env) == ["one", "three"]


def test_ignores_non_session_variables_and_duplicate_values():
    env = {"SESSION": "same", "SESSION1": "same", "SESSION2": "second", "SESSION_EXTRA": "ignored", "SESSION, SESSION1, SESSION2, ...": "legacy,ignored"}
    assert load_assistant_sessions(env) == ["same", "second"]


def test_no_sessions_returns_empty_list():
    assert load_assistant_sessions({"API_ID": "123"}) == []
