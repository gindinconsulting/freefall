# Freefall Basejump for macOS

This experimental branch adds a local search workflow to Freefall. It keeps the normal command parser, confirmations, cancellation, and stale element checks in the execution path.

## Local build

With the developer tools installed and a trusted copy of Freefall 0.3.0 in Applications, run `scripts/build_basejump.sh`. The script builds the Swift app, copies the installed Python runtime into a staging directory, replaces its Freefall module with this checkout and signs the result locally. The output is `app/build/Freefall Basejump.app`. The installer and release links elsewhere in the README refer to upstream.

Move the app into Applications. Quit any other copy of Freefall first because both use the same shortcuts. Complete onboarding and grant macOS permissions to the new app. The local signature can require new grants after rebuilding. Use the Drive mode control to opt in to foreground input. The preview uses port 18765, separate preferences, history, notes, memory, logs, and Keychain service. It reads the same provider configuration in `~/.config/freefall/config.toml` as upstream. The two apps share Freefall's acting lock. Upstream app updates are disabled in the preview.

## What changes

- Under **Settings → Privacy → What the model sees**, the whole-screen accessibility option adds numbered controls to screenshots. Drive uses the foreground app. Background can use the app just acted in for up to 30 seconds. Labels and field values can include content obscured by other windows. Only enable this for a provider you trust with this data. Private app capture stays bound to its selected process.
- For English Gmail searches in Chrome on macOS Drive, the planner gets precise guidance when one address bar shows the Gmail host, one Search mail input and one enabled Search mail button are present. The model still writes the query. It can change its wording or get the date range wrong. A requested new window, tab or account does not use this shortcut.
- Missing or partial controls can fall back to visual guidance. This less reliable path does not have the same verification as element-based input. A named Search mail button on Gmail starts a bounded wait for the corresponding search location and field value. A matching location helps identify the submitted query. It cannot establish that all results have rendered. An unverified result should be checked before trying again.
- Consecutive successful Search or Search mail button presses with the same accessible name are suppressed until an intervening mutation. Changed element numbers alone no longer trigger another search. Other clicks and keyboard shortcuts are outside this guard.
- Short Chrome open and window scroll requests can bypass planning. The usual executor checks still apply. An unspecified window scroll defaults to downward.
- The local preview sets `FREEFALL_SETTLE_QUIET_S=0.35` and `FREEFALL_ADAPTIVE_REASONING=true` unless provided in its launch environment. Where enabled, the first low-risk search turn on a loopback OpenAI-compatible provider requests low effort. Follow-up turns keep the configured effort. The normal configuration defaults remain off in the CLI. The local decision checker is separate. Set `FREEFALL_ADAPTIVE_REASONING=false` in the launch environment to use fixed effort.
- The planner reports a reasoning-only token limit explicitly and never replays the whole request on that error. Confirmation failures now show the reason in task history.

## Upstream credit

Based on [upstream 67d3757](https://github.com/walidboulanouar/freefall/commit/67d3757). This branch cherry-picks [whole-screen controls](https://github.com/walidboulanouar/freefall/pull/1820), [settling](https://github.com/walidboulanouar/freefall/pull/1821), [optional app activation](https://github.com/walidboulanouar/freefall/pull/1822), [stop reasons](https://github.com/walidboulanouar/freefall/pull/1650), and [single-turn keyboard focus](https://github.com/walidboulanouar/freefall/pull/2146). The limited local effort policy and token-limit diagnostic draw on [adaptive reasoning](https://github.com/walidboulanouar/freefall/pull/1505) and [provider error handling](https://github.com/walidboulanouar/freefall/pull/1737).

## Regression checks

Run `python -m pytest tests/test_basejump_search.py tests/test_elements.py tests/test_settle_quiet.py tests/test_planner_chat_return.py` from a development environment and `app/scripts/test.sh --filter 'WorkingAppTests|InstantClientTests|BasejumpPrivacyTests'` on macOS. These are offline tests. For a first desktop test, use a disposable app and verify the state independently of the planner's completion message.
