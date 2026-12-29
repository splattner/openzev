# Container and release workflow permissions

- Spec ID: SPEC-2026-12-workflow-permissions
- Status: Completed
- Scope: Minor
- Type: Change
- Owners: contributors
- Created: 2026-12-27
- Impacted Areas: infra

## Trust boundaries

A step condition cannot withhold a job's token from other actions in that job.
Use [job permissions](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#permissions)
and separate runners for PR validation and publication. Treat fork and same-repository
PR builds alike. Keep changes to workflows, the default branch, release tags and
manual deployments under maintainer control. This policy governs the checked-in
jobs and cannot protect against someone authorized to replace their definitions.

All PR jobs have read-only tokens, including the PR Quality production image
smoke check. Every checkout sets `persist-credentials: false`. The five
workflows below default to `permissions: {}` and grant only the scopes listed.

| Workflow | Job | Token permissions |
|---|---|---|
| Container Build Check | `build` | contents read |
| Container Build Check | `publish` | contents read, packages write, id-token write |
| Release Please | `release-please` | contents write, pull-requests write |
| Release Please | `release-images` call | contents write, packages write, id-token write |
| Release Please | `release-charts` call | contents write |
| Release Please | `publish-site` call | contents read, pages write, id-token write |
| Release Images | `build-push-sign` | contents read, packages write, id-token write |
| Release Images | `publish-release-assets` | contents write |
| Release Charts | `release-charts` | contents write |
| Publish Site | `build` | contents read |
| Publish Site | `deploy` | pages write, id-token write |

[Reusable workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/reusing-workflow-configurations)
receive the caller's event, workflow identity and built-in `GITHUB_TOKEN`. Each
call grants the union needed by its jobs, which can only reduce those permissions.
Pass no additional secrets.

## Events and outputs

- PRs targeting `main` build backend, frontend and fullstack with `push: false`
  and no registry login. Pushes to `refs/heads/main` run the separate publisher
  with the same matrix and build arguments. Both keep the existing prose exclusions.
  Preview tags are `main` and `main-<short-sha>`.
- Only when `release-please.yml` on `main` reports `release_created == 'true'`
  does it call Release Images and Release Charts. Both also accept a published
  release directly. Release Images requires the [release tag and SHA](https://github.com/googleapis/release-please-action/blob/27f1e904f8f8f51ba798e71484ab92895a74d0dc/README.md#outputs)
  as `tag_name` and `release_sha` on a call, or uses the [release event](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#release)
  tag and SHA. Build images and take deployment files from that commit even
  when a later push triggers publication. Set the OCI revision to that SHA.
  Publish the version tag and `latest`. Only Release Images publishes images with
  `OPENZEV_RELEASE=true` alongside `OCI_VERSION` from the tag. The backend and
  fullstack builds use them to write [runtime release metadata](2026-12-installation-statistics.md).
  Preview builds leave the marker at its false default. PR Quality tests both
  marker states in local images without publishing them.
- Both publishers push to GHCR with provenance and SBOM, run Trivy, then use
  OIDC for keyless cosign signatures and SPDX attestations against the digest.
  [Fulcio](https://github.com/sigstore/fulcio/blob/main/docs/oidc.md#github)
  identifies the signing workflow by `job_workflow_ref`. Preview SBOMs stay as
  run artifacts. After all release images succeed, download only `sbom-*`
  artifacts. Require a matching SPDX file per image when attaching the SBOMs,
  `docker-compose.yml` and `env.production.example` to the release.
- Release Charts requires the same `release_sha` on a call, or uses the release
  event's SHA, and checks out that commit with full history. Chart Releaser
  [compares `HEAD` with the latest tag before it](https://github.com/helm/chart-releaser-action/blob/92c6b97fa9f664492a2592e0d1d80bc6bf378957/cr.sh).
  From a later push it would find the new release tag and skip the chart, or
  package changes made after the tag.
- Chart Releaser reads public Git refs and uses the step's `CR_TOKEN` in
  [`pushToPagesBranch`](https://github.com/helm/chart-releaser/blob/v1.10.0/pkg/releaser/releaser.go)
  to push to `gh-pages`. Private repositories would also need authenticated
  Git reads. After the chart call succeeds, Release Please calls Publish Site.
- Direct site builds run for matching site changes on `main` or a manual
  dispatch on the ref the maintainer selects. Build the site, guide and Helm
  repository into the Pages artifact. Only a successful build permits deployment
  to the `github-pages` environment. Use its deployment branch rules to restrict
  which refs can go live, including on manual runs.

## Verification and recovery

`backend/config/test_workflow_permissions.py` parses YAML offline. Its 13 cases cover
`test_checkouts_drop_credentials_and_pr_jobs_are_read_only`, `test_job_permissions`
(five workflows), `test_pr_builds_have_no_publish_path`,
`test_release_calls_require_a_new_release`, `test_reusable_publishers_reject_pr_callers`,
`test_preview_and_release_images_are_signed_and_attested`,
`test_release_images_and_files_use_the_tagged_commit`,
`test_release_charts_use_the_tagged_commit` and
`test_release_assets_follow_successful_image_jobs`.

No migrations, new secrets or deployment settings are required. Keep caller and
callee changes together, including the caller ref if the workflow is renamed.
Check the tag, digests, signatures, attachments, chart index and Pages contents
for partial publication. Retry a failed job for transient errors only.
[Reruns](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs)
use the original commit and ref. Fixing a grant on `main` does not replay a
created release. Cut a new release from the corrected commit if needed.
Reverting restores broader grants for future runs and leaves existing outputs in place.
