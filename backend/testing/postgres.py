"""Coordinate two real PostgreSQL connections in transaction tests."""

from concurrent.futures import Future
from time import monotonic, sleep

import pytest
from django.db import connection, connections


def blocked_call(pool, call, expected_query):
    """Start a competing call and return its future once this transaction blocks it."""
    pid = Future()

    def run():
        try:
            with connection.cursor() as cursor:
                cursor.execute("SET lock_timeout = '10s'")
                cursor.execute("SELECT pg_backend_pid()")
                pid.set_result(cursor.fetchone()[0])
            return call()
        finally:
            connections.close_all()

    future = pool.submit(run)
    contender = pid.result(timeout=10)
    deadline = monotonic() + 5
    with connection.cursor() as cursor:
        while monotonic() < deadline:
            if future.done():
                future.result()
                pytest.fail("Competing call completed without waiting")
            cursor.execute("SELECT pg_backend_pid() = ANY(pg_blocking_pids(%s))", [contender])
            if cursor.fetchone()[0]:
                cursor.execute("SELECT pg_stat_clear_snapshot()")
                cursor.execute("SELECT query FROM pg_stat_activity WHERE pid = %s", [contender])
                query = cursor.fetchone()[0]
                assert query.startswith("SELECT") and ("FOR " in query or "pg_advisory_xact_lock" in query), query
                assert expected_query in query, f"Expected a lock wait on {expected_query}, got: {query}"
                return future
            sleep(0.01)
    pytest.fail("Competing call did not wait for the holding transaction")
