# Releasing Ford Connect

The Marketplace installs a published GitHub release; a tag alone is not
a version to it.

## Tagging convention

> [!IMPORTANT]
> **The release tag must equal `version` in
> `custom_components/ford_connect/manifest.json`, as a bare version without a
> leading `v`** (e.g. `0.1.0`, `0.2.0b1`).

The Marketplace shows the tag as the version and refuses to install an
integration whose manifest has no loadable `version`. `pyproject.toml`
stays at `0.0.0`: it is never packaged.

## Release process

1. **Bump the version**: open a PR that sets `version` in
   `manifest.json`. If the release needs a newer Home Assistant, raise
   `homeassistant` in `hacs.json` in the same PR, since the Marketplace
   offers older releases to installs that don't meet it.
2. **Verify CI**: merge it once the `CI` workflow is green, hassfest
   and the HACS action included, and check `CI` is green on `main`.
3. **Draft a GitHub release**:
   - Go to GitHub Releases: **Draft a new release**.
   - **Choose a tag**: the new version as a bare tag (e.g. `0.1.0`).
   - **Target**: `main`.
   - **Title**: the version number.
   - **Description**: release notes; call out anything users must
     change, such as entity IDs or the redirect URL.
   - **Set as a pre-release** for an alpha, beta or release candidate.
     The Marketplace offers those only to users who include
     pre-releases.
4. **Publish the release**.

The Marketplace catalog picks a release up within several hours: its
data is regenerated every 4 hours and read every 6.
