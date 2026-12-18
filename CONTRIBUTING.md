# Contributing to TrueNAS Link

Thank you for helping. Many people run this integration, and a release reaches all of them through the Marketplace, so every change follows the same rules, however small it is. They apply to everyone, the maintainer included.

## The rules

1. **Every change goes through a pull request.** Nobody pushes to `master`: GitHub refuses it, for administrators too.
2. **Every change is reviewed before it is merged**, also a one-line change to the README. The review reads the whole diff, checks each statement it makes, and its outcome is written on the pull request.
3. **All checks must be green.** A pull request is not merged on a red check, even one it did not cause. That check is fixed first, in its own pull request.
4. **One change per commit**, with a message in English that says what changed and why. Pull requests are merged with a merge commit or a rebase, never squashed.
5. **Only state what was checked.** If the README or the changelog says something was tried on a real system, someone ran it there.
6. **Everything is in English**: code, comments, documentation, commits and pull requests.

## Before you open a pull request

- Check a TrueNAS API method in the [API reference](https://api.truenas.com/) before you add or change a call. Methods are renamed and removed between releases.
- Run the checks that CI runs:

  ```bash
  pipenv install --dev
  black .
  flake8 . --count --select=E9,F63,F7,F82 --show-source --statistics
  python -m mypy -p custom_components.truenas_link
  python -m pytest
  ```

  CI runs the tests on the oldest supported Home Assistant and on the latest one.
- Add a test for a change in behavior.
- Add an entry under `## [Unreleased]` in [`CHANGELOG.md`](CHANGELOG.md) for a change that users can see.
- A new text needs its key in `strings.json` and in every file in `translations/`.

## What the integration will not do

The README's [Security](README.md#security) section makes promises to users. A change that breaks one is not merged:

- Power and workload controls are actions, not switches.
- Actions take no free-form input, such as commands, users or API methods.
- The integration does not read fields that can hold secrets, such as the command of a cron job.
- A read-only entry never changes anything on TrueNAS.
- A new switch that controls TrueNAS is disabled by default and is a config entity.

## Reporting a problem

Open an [issue](https://github.com/anto294/homeassistant-truenas/issues) with your TrueNAS and Home Assistant versions and the [diagnostics](README.md#troubleshooting).
