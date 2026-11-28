# Reproduce FlagGuard

The 23-second video is a single continuous capture of current FlagGuard command results as they arrived from a disposable self-hosted Flagsmith instance. It shows real authenticated HTTP reads against three synthetic flags, not a saved replay. Displayed commands are shorthand; reproduce with README.md. It is not a SaaS deployment.

1. Use the official self-host setup: https://docs.flagsmith.com/deployment-self-hosting/hosting-guides/docker (or Flagsmith Cloud). Create a disposable project with staging and production-demo environments.
2. Create three flags: checkout_v2 enabled in staging and disabled in production-demo; emergency_kill_switch disabled in staging and enabled in production-demo; stable_feature enabled in both. No sensitive values are necessary.
3. Set the two SDK environment keys privately using a secret manager. Run the fresh live-review workflow in README.md. Use --local-port only for the isolated loopback instance. The official Docker setup defaults to port 8000; use --local-port 8000 for that setup, or 18080 only if you deliberately mapped that host port. Never expose the disposable instance to the Internet.
4. Inspect the two detected changes and verify their values in Flagsmith. Pass the exact plan ID to approve; reverse source and target (including their keys) and reuse the prior ID to verify it is rejected.
5. Run python3 -m unittest -v. The included live output was independently obtained from the actual Flagsmith container and pins guard.py via SHA-256. The tool does not write to Flagsmith.

Scope: environment-level evaluated flags only, no identity, segment or multivariate allocation analysis. This is a local CI review helper, not an authentication or deployment system. AI assisted development; entrant must understand and explain the implementation.

The included transcript is the sanitized output captured during that run. Keys and raw flag values were not recorded. Approval binds labels and snapshot content, not authenticated environment identity.

Recording provenance: the continuous live video was recorded before the HTTP transport-error handling patch. The successful drift/approval behavior is unchanged and was revalidated against the same disposable Flagsmith service after that patch.
