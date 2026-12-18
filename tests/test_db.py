from omnicast import config
from omnicast.storage import db


def test_migrations_create_tables_and_are_idempotent():
    assert db.init() == len(db.MIGRATIONS)
    assert db.init() == len(db.MIGRATIONS)     # chạy lại không lỗi, không tăng phiên bản
    with db.connect() as conn:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"settings", "brands", "connections", "channels", "jobs"} <= tables


def test_db_lives_in_isolated_dir(isolated):
    assert config.db_path().is_relative_to(isolated)
    assert config.db_path().exists()


def test_connect_rolls_back_on_error():
    try:
        with db.connect() as conn:
            conn.execute("INSERT INTO settings (key, value_json) VALUES ('a', '1')")
            raise RuntimeError("lỗi giữa chừng")
    except RuntimeError:
        pass
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM settings").fetchone()[0] == 0
