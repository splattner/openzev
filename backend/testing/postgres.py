"""Coordinate two real PostgreSQL connections in transaction tests."""

from concurrent.futures import Future
from time import monotonic, sleep

import pytest
from django.db import connection, connections


def blocked_call(pool, call, expected_query, *, expected_namespace=None):
    """Start a competing call and return its future once this transaction blocks it."""
    pid = Future()
    statement = None

    def capture_query(execute, sql, params, many, context):
        # pg_stat_activity can truncate a long SELECT before its FROM or FOR UPDATE clause.
        nonlocal statement
        statement = (sql, params)
        return execute(sql, params, many, context)

    def run():
        try:
            with connection.cursor() as cursor:
                cursor.execute("SET lock_timeout = '10s'")
                cursor.execute("SELECT pg_backend_pid()")
                pid.set_result(cursor.fetchone()[0])
            with connection.execute_wrapper(capture_query):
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
                assert statement is not None, "No SQL captured for the blocked call"
                query, params = statement
                assert query.startswith("SELECT") and ("FOR " in query or "pg_advisory_xact_lock" in query), query
                assert expected_query in query, f"Expected a lock wait on {expected_query}, got: {query}"
                if expected_namespace is not None:
                    # Two-key advisory locks bind the namespace as their first argument.
                    assert params and params[0] == expected_namespace
                return future
            sleep(0.01)
    pytest.fail("Competing call did not wait for the holding transaction")
