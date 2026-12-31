"""Exercise the real challenge/proof round trip when setting up a protected operation."""

REAUTH = "/api/v1/auth/me/reauth/"


def verify(client, challenge, *, password="pass1234", code=None, passkey=None):
    if passkey:
        options = client.post(REAUTH, {"challenge": challenge, "method": "begin_passkey"}, format="json")
        assert options.status_code == 200, options.data
        data = {"method": "passkey", "credential": passkey.assert_(options.data)}
    else:
        data = {"method": "password", "password": password}
        if code:
            data["code"] = code
    return client.post(REAUTH, {"challenge": challenge, **data}, format="json")


def sensitive(client, url, data=None, *, method="post", first_setup=False, **credentials):
    write = getattr(client, method)
    if data is None:
        data = {}
    response = write(url, data, format="json")
    if first_setup:
        assert response.status_code == 200, response.data
        return response
    assert not 200 <= response.status_code < 300, f"{method} {url} succeeded without reauthentication"
    if response.status_code != 403 or response.data.get("code") != "reauth_required":
        return response
    params = response.data["params"]
    if "passkey" in params["methods"] and not credentials:
        credentials["passkey"] = client.test_passkey
    confirmation = verify(client, params["challenge"], **credentials)
    assert confirmation.status_code == 200, confirmation.data
    return write(url, data, format="json", HTTP_X_REAUTH_TOKEN=confirmation.data["proof"])
