# Security policy

## Supported versions

Security fixes target the current stable RTX 4090 release and maintained
development branch. Older releases remain available for reproducibility but
are not promised security backports. Always check the
[latest stable release](https://github.com/spk-c/ninfer-all-rtx4090/releases/latest)
and its qualification notes.

## Reporting a vulnerability

Please use [privately report a vulnerability](https://github.com/spk-c/ninfer-all-rtx4090/security/advisories/new)
rather than publishing exploit details in Issues or Discussions. Include the
affected release/commit, operating system, driver, model/runtime configuration,
a minimal reproducible example, impact, and any proposed fix. Remove credentials,
private prompts, customer data and API keys from logs. If private reporting is
unavailable, open a minimal issue requesting a private contact channel without
disclosing sensitive details. We aim to acknowledge reports when practical;
no fixed response or remediation SLA is promised.

## Deployment and artifact safety

- Bind the inference API to loopback by default. For remote serving, configure
  authentication, TLS and network access controls; do not expose an unauthenticated
  local monitor or API to the public Internet.
- Download release assets from the official repository and verify the provided
  SHA-256 manifests. Third-party model weights, scripts and dependencies have
  separate trust and licensing requirements.
- Never submit private logs or secrets in public benchmark reports.
- Security reports about upstream code may be coordinated with upstream
  maintainers. Do not assume the release's Stable label is a security audit.
