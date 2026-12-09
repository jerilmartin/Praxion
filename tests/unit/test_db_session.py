"""
Unit tests – database session URL normalization for Supabase PostgreSQL.
"""

from app.db.session import _build_engine, _prepare_async_db_args


def test_supabase_pooler_url_sets_ssl_and_disables_statement_cache():
    raw_url = (
        "postgresql+asyncpg://postgres.proj123:secret@"
        "aws-0-ap-south-1.pooler.supabase.com:6543/postgres?sslmode=require&pgbouncer=true"
    )
    cleaned_url, connect_args = _prepare_async_db_args(raw_url)

    assert "sslmode" not in cleaned_url
    assert "pgbouncer" not in cleaned_url
    assert connect_args["ssl"] == "require"
    assert connect_args["statement_cache_size"] == 0

    engine = _build_engine(raw_url)
    assert engine is not None


def test_sqlite_url_sets_check_same_thread():
    cleaned_url, connect_args = _prepare_async_db_args("sqlite+aiosqlite:///./test.db")
    assert cleaned_url == "sqlite+aiosqlite:///./test.db"
    assert connect_args == {"check_same_thread": False}
