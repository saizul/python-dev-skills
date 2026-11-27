# Typing patterns for the hard cases

Target syntax: Python 3.10+ (`X | None`, `list[int]`). For 3.8/3.9 add
`from __future__ import annotations` (annotations only) or import from `typing_extensions`.

## Optional narrowing (union-attr, reportOptionalMemberAccess)

```python
def owner_email(repo: Repo) -> str:
    if repo.owner is None:
        raise LookupError(f"{repo.name} has no owner")
    return repo.owner.email  # narrowed to Owner
```

Prefer an early return/raise over `assert x is not None` in production paths (asserts
disappear under `python -O`).

## Duck typing: Protocol instead of a base class

```python
from typing import Protocol


class SupportsRead(Protocol):
    def read(self, n: int = -1, /) -> bytes: ...


def checksum(src: SupportsRead) -> str: ...
```

## Dicts with a fixed shape: TypedDict

```python
from typing import NotRequired, TypedDict


class Event(TypedDict):
    id: str
    kind: str
    payload: dict[str, object]
    retries: NotRequired[int]
```

Use a dataclass instead when you control construction; TypedDict is for JSON you receive.

## Return type depends on an argument: overload

```python
from typing import Literal, overload


@overload
def load(path: str, raw: Literal[True]) -> bytes: ...
@overload
def load(path: str, raw: Literal[False] = ...) -> str: ...
def load(path: str, raw: bool = False) -> str | bytes: ...
```

## Decorators that keep the signature: ParamSpec

```python
from collections.abc import Callable
from functools import wraps
from typing import ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")


def logged(fn: Callable[P, R]) -> Callable[P, R]:
    @wraps(fn)
    def inner(*args: P.args, **kwargs: P.kwargs) -> R:
        return fn(*args, **kwargs)

    return inner
```

On Python 3.12+ the generic syntax `def logged[**P, R](fn: Callable[P, R]) -> Callable[P, R]` works too.

## Custom narrowing: TypeGuard / TypeIs

```python
from typing_extensions import TypeIs


def is_str_list(val: list[object]) -> TypeIs[list[str]]:
    return all(isinstance(x, str) for x in val)
```

## Escape hatches, in order of preference

1. Fix the code or the annotation.
2. `typing.cast(T, value)` at a boundary where you know more than the checker, with a comment.
3. `# type: ignore[specific-code]  # reason` on one line.
4. `Any` for a value that is truly dynamic; keep it at the edge, not in core models.

Never `# type: ignore` without a code (enable `ignore-without-code`).

## Common error codes

| mypy | pyright | Usual cause |
| --- | --- | --- |
| `import-untyped` | `reportMissingTypeStubs` | Library has no `py.typed`; install `types-<lib>` |
| `import-not-found` | `reportMissingImports` | Dependency missing in the checker's environment |
| `no-untyped-def` | (strict) | Function lacks annotations |
| `union-attr` | `reportOptionalMemberAccess` | Using an Optional without narrowing |
| `arg-type` | `reportArgumentType` | Caller passes the wrong type |
| `assignment` | `reportAssignmentType` | Variable reused with another type |
| `attr-defined` | `reportAttributeAccessIssue` | Typo or dynamic attribute |
| `override` | `reportIncompatibleMethodOverride` | Subclass signature narrows parameters |
| `var-annotated` | - | Empty container without a type |
