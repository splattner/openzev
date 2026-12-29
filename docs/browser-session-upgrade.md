# Browser session upgrade and rollback

Crossing `accounts.0040_browser_session` requires downtime, including on Kubernetes.
An older web replica can accept an individually revoked or expired login and renew it
without recording the rotation. All users must sign in again after this upgrade.
The default idle limit is 30 minutes. The maximum lifetime is 12 hours.
Optional Django administration uses separate sessions without this idle policy.
Leave it disabled unless a separate access policy covers the staff interface.

## Upgrade

1. Take and verify a database backup. Announce downtime and ask users to save work.
2. Serve a maintenance response at the proxy. Drain all requests, including OAuth
   callbacks, and stop old web, worker and scheduler processes. Disable automatic
   restarts for the duration of maintenance. Leave PostgreSQL and Valkey running.
3. Run `python manage.py migrate` once with the new version. Deploy the new frontend,
   backend, worker and scheduler together. The session table starts empty. Legacy
   main and parked JWTs cannot create a session. No signing key change is required.
4. Check sign-in, session review and sign-out with a test account. Restore traffic
   and ask users to reload open tabs. If the upgrade also crosses `accounts.0028`
   and `0029`, observe the [credential provenance rules](credential-provenance-upgrade.md).

With the downloaded release stack and the upgraded image selected in the environment,
run the following during the maintenance window.

```bash
docker compose pull
docker compose stop app worker beat
docker compose up -d db valkey
docker compose run --rm --no-deps app python manage.py migrate
docker compose up -d app worker beat
```

For the split source stack replace `app` with `backend`, also stop and start `frontend`,
and build the images first. For Helm, block ingress, pause autoscaling and reconciliation
and scale old frontend, backend, worker and Beat deployments to zero. Wait for all old
pods to terminate. Run the migration in a one-off pod with the new backend image and
production environment. Upgrade the chart and check only new pods are ready before
resuming autoscaling, reconciliation and traffic.

## Rollback

1. Reapply the maintenance block and drain all processes as above. Keep the new
   image and database schema available. Never restore an old snapshot without
   invalidating its sessions. A snapshot can bring retired credentials back.
2. With the **new** code, run `python manage.py retire_browser_sessions --confirm`
   against the database that will serve traffic. For the release stack use
   `docker compose run --rm --no-deps app python manage.py retire_browser_sessions --confirm`.
   The command atomically increments every account's session version, including
   accounts with no recorded login, deletes all login rows, OAuth states and
   exchange codes, and records an audit event. It leaves API keys untouched.
   Keep traffic blocked if the command fails.
3. Clear browser authentication cookies and pending sign-in flows. The additional
   table and nullable column can stay in place for the previous application.
   If removing them, check other migration dependencies and reverse only the
   browser-session migration after retirement. Restore the previous application
   and frontend together. Verify fresh sign-in before reopening traffic.
