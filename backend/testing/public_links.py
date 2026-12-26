"""Credential cases shared by invoice and onboarding tests."""


def wrong_secret(secret: str) -> str:
    """Change one character so the secret still reaches the comparison."""
    return ("A" if secret[0] != "A" else "B") + secret[1:]


def malformed_credentials(prefix, secret):
    for value in (
        None, 1234567890123456, [prefix], {"prefix": prefix},
        "", "a" * 15, "a" * 17, "A" * 16, "g" * 16, "é" * 16, prefix + "\n",
    ):
        yield value, secret
    for value in (
        None, True, 42, [secret], {"s": secret},
        "", "a" * 42, "a" * 44, "+" * 43, "é" * 43, secret + "\n",
    ):
        yield prefix, value


def malformed_link_bodies(prefix, secret):
    return (
        ("array body", [prefix, secret]),
        ("array prefix", {"prefix": [prefix], "s": secret}),
        ("long prefix", {"prefix": "a" * 512, "s": secret}),
        ("null byte in prefix", {"prefix": "\x00" + prefix[1:], "s": secret}),
        ("non-ASCII secret", {"prefix": prefix, "s": "é" + secret[1:]}),
        ("array secret", {"prefix": prefix, "s": [secret]}),
    )
