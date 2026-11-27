---
name: typing-adoption
description: Plan and run gradual adoption of static typing in an existing Python codebase with mypy or pyright - baseline run, per-module strictness overrides, ignore_missing_imports and stub packages, typing the public API first, Protocol/TypedDict/overload patterns, py.typed for libraries, and a CI ratchet so the error count only goes down. Includes a script that summarizes mypy text or JSON output and pyright text or --outputjson output by error code, file and directory, with fix hints and a --max-errors budget. Use when the user wants to add type hints or mypy/pyright to a project, faces hundreds of type errors, asks which errors to fix first, wants to enable strict mode step by step, or asks what an error code like no-untyped-def, union-attr or reportOptionalMemberAccess means.
license: MIT
compatibility: Python 3.8+ standard library only. Reads saved checker output; does not run mypy or pyright itself.
metadata:
  author: Saizul Amin
  version: "0.1.0"
---

# Gradual typing adoption

Turn "mypy prints 1,400 errors" into an ordered plan the team can finish, then lock in
progress with a ratchet. Never mass-insert `# type: ignore` or `Any` to make the number go down.

Paths below are relative to this skill's folder (in Claude Code: `${CLAUDE_SKILL_DIR}`).

## When to use

- Adding mypy or pyright to an untyped or partly typed codebase
- A large list of type errors and no idea where to start
- Moving modules to `strict` one at a time
- Explaining or fixing a specific error code
- Publishing a typed library (`py.typed`, stubs)

## When not to use

- Runtime validation of untrusted data (pydantic, attrs validators); types do not check input
- Lint and formatting rules: ruff (see `project-scaffold` for a config)
- Packaging metadata such as the `Typing :: Typed` classifier: `pyproject-packaging`

## Workflow

1. **Pick one checker.** Keep the one already in use. Otherwise: mypy for most
   projects and plugin ecosystems (Django, pydantic, SQLAlchemy), pyright/basedpyright
   when the team uses VS Code/Pylance and wants speed. Running both doubles the noise.
2. **Record a baseline** with a permissive config (see
   [references/config.md](references/config.md) for the full mypy and pyright snippets):
   ```bash
   mypy src/ > mypy.txt                 # or: mypy -O json src/ > mypy.jsonl (mypy 1.11+)
   pyright --outputjson > pyright.json  # or: pyright > pyright.txt
   ```
3. **Summarize (read-only).**
   ```bash
   python3 scripts/type_report.py mypy.txt
   python3 scripts/type_report.py pyright.json --json --top 20
   python3 scripts/type_report.py mypy.txt --source src/      # also lists clean files
   mypy src/ | python3 scripts/type_report.py - --max-errors 850
   ```
   Format is auto-detected. Exit 1 only when `--max-errors` is exceeded, 2 on unreadable input.
4. **Order the work** from the summary:
   1. Environment errors first (`import-not-found`, `import-untyped`,
      `reportMissingImports`): install `types-*` stubs or the dependency into the
      checker's environment; add a per-module `ignore_missing_imports` only for libraries
      with no types at all. These often hide hundreds of follow-on errors.
   2. Real bugs: `union-attr`/`reportOptionalMemberAccess`, `arg-type`, `return-value`,
      `call-arg`. Fix the code, not the annotation, when the checker is right.
   3. Annotate boundaries: public functions, then modules with the most callers. Each
      annotated module removes errors elsewhere.
   4. Bulk annotation (`no-untyped-def`, `var-annotated`) last; tools such as
      `pyannotate`, `monkeytype` or `autotyping` can draft them, review every change.
   Patterns for the hard cases (Protocol, TypedDict, overload, TypeGuard, generics,
   decorators with ParamSpec) are in [references/patterns.md](references/patterns.md).
5. **Ratchet.** Put the current count in CI and lower it in every PR that fixes errors:
   ```bash
   mypy src/ | python3 scripts/type_report.py - --max-errors 850
   ```
   Move clean packages to strict with per-module overrides; never weaken strict modules.
6. **For libraries:** add an empty `src/<pkg>/py.typed`, the `Typing :: Typed`
   classifier, and check the wheel contains `py.typed`.
7. **Report** the plan with numbers and the first PR-sized batch of fixes. Ask before
   adding any `# type: ignore[code]`; each one needs a code and a reason.

## Output

```
Typing plan for acme (mypy 1.13, baseline 1,412 errors in 96 files)

1. Environment (412): pip install types-requests types-PyYAML; boto3 -> boto3-stubs[s3]
2. Real bugs (37 union-attr, 21 arg-type): src/acme/billing.py first (58 errors)
3. Annotate public API of acme.api and acme.models (est. -300 errors)
4. Strict now: acme.utils, acme.config (already clean)
CI: mypy src/ | python3 type_report.py - --max-errors 1412, lower with every PR
```
