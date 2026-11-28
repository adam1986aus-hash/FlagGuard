# FlagGuard — Flagsmith release review
Read-only gate for comparing flag changes between environments. A redacted plan fingerprint binds human approval to both complete snapshots and environment labels. Changes invalidate previous approval. Not a deployment engine, authentication system or signed approval service. Use trusted local storage; flag names and hashes are visible (hashes are not encryption). Never publish real snapshots or keys.

Python 3.11+, no third-party dependencies. Run python3 -m unittest -v.
Set FLAGSMITH_ENVIRONMENT_KEY privately to the staging SDK key, then:
    python3 guard.py snapshot staging staging.private.json
Switch the key privately to the target environment:
    python3 guard.py snapshot production production.private.json
    python3 guard.py review staging.private.json production.private.json
Review changes and pass the displayed plan_id explicitly to:
    python3 guard.py approve staging.private.json production.private.json --plan-id PLAN_ID approval.private.json
    python3 guard.py review staging.private.json production.private.json --approval approval.private.json
Exit codes: 0 no drift/approved, 1 review required, 2 invalid input/API failure. No remote write.
Official API: https://docs.flagsmith.com/integrating-with-flagsmith/flagsmith-api-overview/flags-api
Validated against a disposable self-hosted Flagsmith service with three synthetic flags in two environments. See the demonstration; no production mutation or cloud-hosted execution is claimed.

For a disposable self-hosted Flagsmith instance, follow https://docs.flagsmith.com/deployment-self-hosting/hosting-guides/docker and add --local-port 8000 (or your mapped loopback port, such as 18080) to each snapshot command. The endpoint is always loopback, so environment keys never go to arbitrary hosts. Live verification must use genuine test flags and actual API output.


## Fresh CI review (no raw snapshot files)
Set distinct environment SDK keys in `FLAGSMITH_SOURCE_KEY` and `FLAGSMITH_TARGET_KEY` using your secret manager. Run:

    python3 guard.py live-review staging production

Exit 1 means stop the release for human review. After reviewing the plan and checking flag values in Flagsmith, pass the exact printed plan ID:

    python3 guard.py live-review staging production --approved-plan-id PLAN_ID

Both environments are fetched again; any changed flag state or label invalidates the prior approval. For local self-hosted demo append `--local-port 8000` (or your mapped loopback port, such as 18080). Loopback requests bypass configured HTTP proxies. This is a read-only comparison of environment-level evaluated flags, not identity/segment rollout analysis, remote mutation, or authenticated approval. Keep plan IDs and approval controls in trusted CI configuration; they are not secrets or signatures. An empty valid API response may represent a real empty environment; verify environment selection before release.

## Approval boundary
The fingerprint binds labels and flag content, not authenticated environment identity, SDK keys, endpoint or reviewer. Identical labels and content on a different project can produce the same plan ID. Use a single trusted project and fixed CI configuration; discard approvals when endpoint, project or keys change. Do not share approval IDs across projects. This is not a security authorization boundary. Snapshot JSON is read and written as UTF-8 independent of system locale.
