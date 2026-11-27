# Security Policy

## Supported versions

| Version | Supported |
| --- | --- |
| 0.1.x | yes |

## What counts as a vulnerability

These skills are run by AI agents on real codebases, so unsafe guidance is treated like a
code vulnerability:

- A script that prints a secret value (index-URL credentials, tokens, `.pypirc` content)
  instead of only its location
- A script that imports or executes the code it inspects, makes network calls, or writes
  outside the directory it was given (`scaffold.py` writes only under `--dir/NAME`)
- Command or code injection: crafted `pyproject.toml`, requirements, checker output or
  test files that make a script execute something
- A `SKILL.md` workflow that tells the agent to publish packages, upgrade or install
  dependencies, delete files or run privileged commands without asking the user first
- Advice that is wrong in a way that leaves users exposed, e.g. a retry pattern that
  repeats non-idempotent payments

A check that misses a problem (false negative) is a normal bug: please open an issue.

`profile_summary.py` loads pstats dumps with the standard library's `pstats` module
(marshal data). Only load profiles you created; this is documented and not a vulnerability.

## Reporting

Please **do not** open a public issue. Use
[GitHub private vulnerability reporting](https://github.com/saizul/python-dev-skills/security/advisories/new)
with the affected skill, version, impact and steps to reproduce. Remove real hostnames,
credentials and proprietary code from examples.

You will get an answer within 5 working days. Fixes are released as soon as possible and
credited in the changelog unless you prefer otherwise.
