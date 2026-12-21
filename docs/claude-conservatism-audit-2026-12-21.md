# Claude conservatism audit: Gorgon launcher diagnostics

Date: 2026-12-21

## Scope and single concern

Pattern-based, non-exhaustive review limited to one concern for this PR: whether launcher error handling hides failures that the user needs to see. Recommendations only; no source files were changed. Other components are not re-audited in this PR in order to follow the repository's one-concern-per-PR rule.

## Findings

### Simplification candidate: preserve fail-closed behavior but report the failure

[gorgon/launcher.py](https://github.com/JosiahAlanLee/Gorgon/blob/90c3954ed1c3bbf00d96e1ca60f1c695c433762b/gorgon/launcher.py), lines 63-72, converts malformed or unreadable state to `{}`. The launcher documentation says this preserves status and stop without signaling unverified processes. Keep that fail-closed signaling, but surface missing, malformed, and unreadable status as distinct states.

The same file's `save_score` at lines 154-161 suppresses save errors so cleanup can continue. Keep the cleanup, but include the save failure in the final state instead of letting successful cleanup imply a successful save.

### Intentional safeguards to keep as context

The process-identity checks and strict configuration parsing in [gorgon/config.py](https://github.com/JosiahAlanLee/Gorgon/blob/90c3954ed1c3bbf00d96e1ca60f1c695c433762b/gorgon/config.py) and [docs/LAUNCHER.md](https://github.com/JosiahAlanLee/Gorgon/blob/90c3954ed1c3bbf00d96e1ca60f1c695c433762b/docs/LAUNCHER.md) prevent signals or settings from being applied to the wrong process or from ambiguous input. The recommendation is better diagnostics, not weaker verification.

## Verification

Documentation-only report. **Not tested:** no code was changed and no test suite was run. **Tested:** link and evidence references were checked during the audit; no behavioral test was performed.
