import pytest

from pledge.config import ConfigError, Settings

# ---------- configuration ----------

GOOD = {"PLEDGE_KEY_PEPPER": "p" * 32}


def test_settings_from_env():
    s = Settings.from_env(
        {**GOOD, "PLEDGE_PORT": "9000", "PLEDGE_DB_PATH": "/data/x.db", "PLEDGE_LOG_LEVEL": "debug"}
    )
    assert (s.port, s.db_path, s.log_level) == (9000, "/data/x.db", "DEBUG")
    assert Settings.from_env(GOOD).rate_limit_per_minute == 120


@pytest.mark.parametrize(
    "env",
    [
        {},
        {"PLEDGE_KEY_PEPPER": "short"},
        {**GOOD, "PLEDGE_PORT": "abc"},
        {**GOOD, "PLEDGE_PORT": "0"},
        {**GOOD, "PLEDGE_REQUEST_TIMEOUT_SECONDS": "-1"},
        {**GOOD, "PLEDGE_REQUEST_TIMEOUT_SECONDS": "soon"},
        {**GOOD, "PLEDGE_LOG_LEVEL": "LOUD"},
    ],
)
def test_bad_settings_fail_fast(env):
    with pytest.raises(ConfigError):
        Settings.from_env(env)
