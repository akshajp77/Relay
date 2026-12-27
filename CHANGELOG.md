# Changelog

## Unreleased

- Rank observed failures by dependency reach and timing. Added a sanitized replay and regression tests.

## 0.5.0

- Separated the catalog fault injector from the one-shot recovery controller.
- Verified one live recovery in 12.362 seconds from the first qualifying failure to two successful checks. Injection to verification took 15.373 seconds. The injector fallback did not run.
- Fixed the drill cleanup path to preserve the original container identity.
- Included the local SQLite recovery lab, read-only monitoring and a guarded catalog restart policy.
- Added staged tests and GitHub Actions configuration.
