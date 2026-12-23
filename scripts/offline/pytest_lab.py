"""Guard the disposable test database before running fixtures that truncate it."""
import os
import sys
from pathlib import Path

from sqlalchemy.engine import make_url


def main() -> int:
    if len(sys.argv) < 2:
        raise SystemExit("Usage: pytest_lab.py LAB [pytest arguments]")
    lab = Path(sys.argv[1]).resolve()
    if (Path.cwd() / ".env").exists():
        raise SystemExit("Refusing tests in a backend with .env")
    dev = make_url(os.environ["DATABASE_URL"])
    test = make_url(os.environ["DATABASE_URL_TEST"])
    valid = (
        os.environ.get("NETWORK_PROFILE") == "offline"
        and dev.get_backend_name() == test.get_backend_name() == "postgresql"
        and dev.database == "guildbox"
        and test.database == "guildbox_test"
        and dev.username == test.username == "guildbox"
        and not dev.host and not test.host
        and not dev.password and not test.password
        and dev.query == test.query
        and set(test.query) <= {"host", "port"}
        and test.query.get("host") == str(lab / "pgsock")
        and not any(key.startswith("PG") for key in os.environ)
    )
    if not valid:
        raise SystemExit("Refusing tests: expected private LAB socket and guildbox_test")
    # Fixtures pin mock endpoints; this override is scoped to this process.
    os.environ["NETWORK_PROFILE"] = "default"
    import pytest

    return pytest.main(sys.argv[2:])


if __name__ == "__main__":
    raise SystemExit(main())
