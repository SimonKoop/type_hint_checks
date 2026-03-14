# type_hint_checks

Runtime validation for Python type annotations using lightweight *checked types*.

Only meant as a proof of concept, very incomplete.
Also, I generated the docstrings and most of the readme through github copilot, so it may contain mistakes. 😅 The code itself is human-written though.

## Overview

`type_hint_checks` lets you attach arbitrary validation logic directly to a
type alias so that any function decorated with `@with_checked_assumptions` will
automatically enforce those constraints on its arguments — without any changes
to the call sites.

It ships two public objects:

| Name | Kind | Purpose |
|---|---|---|
| `CheckedType` | class / factory | Create a named `TypeAliasType` with associated assumption callables |
| `with_checked_assumptions` | decorator | Enforce registered assumptions before a function executes |

## Requirements

- Python 3.12+ (uses `type` statement and `TypeAliasType`)

## Quick start

```python
from checking import CheckedType, with_checked_assumptions
from typing import Any

# 1. Define assumption callables ─────────────────────────────────────────────
def non_negative(value: Any, name: str) -> None:
    if value < 0:
        raise ValueError(f"{name} must be non-negative, got {value}")

def in_unit_interval(value: Any, name: str) -> None:
    if not 0 <= value <= 1:
        raise ValueError(f"{name} must be in [0, 1], got {value}")

# 2. Create checked type aliases ─────────────────────────────────────────────
Price    = CheckedType('Price',    float, non_negative)
Discount = CheckedType('Discount', float, in_unit_interval)

# 3. Annotate and decorate ────────────────────────────────────────────────────
@with_checked_assumptions
def apply_discount(price: Price, discount: Discount) -> Price:
    return (1.0 - discount) * price

# 4. Call normally ────────────────────────────────────────────────────────────
apply_discount(200, 0.5)   # → 100.0  ✓
apply_discount(-100, 0.2)  # raises ValueError: Price must be non-negative
apply_discount(200, 50)    # raises ValueError: Discount must be in [0, 1]
```

## API reference

### `CheckedType(name, value, *assumptions, type_params=())`

Creates a [`TypeAliasType`](https://docs.python.org/3/library/typing.html#typing.TypeAliasType)
and registers the given assumption callables under `name`.

| Parameter | Type | Description |
|---|---|---|
| `name` | `str` | Alias name; used as the registry key and in error messages |
| `value` | type | The underlying type (e.g. `float`, `str`, `list[int]`) |
| `*assumptions` | `Callable` | Validation functions `(value, name) -> None` |
| `type_params` | `tuple` | Generic type parameters forwarded to `TypeAliasType` |

Returns the `TypeAliasType` (not a `CheckedType` instance), so it can be used
directly as a type annotation.

#### `CheckedType.register_assumption(annotation, assumption)`

Add an extra assumption to an already-registered alias after creation.

#### `CheckedType.check_assumptions(annotation, value)`

Run all assumptions for `annotation` against `value`.  No-op if `annotation`
is not a registered `CheckedType`.

#### `CheckedType.get(annotation)`

Return the list of assumption callables for `annotation` (or `[]`).

---

### `@with_checked_assumptions`

A function decorator.  Before each call it iterates over the bound arguments,
looks up each parameter's annotation in the `CheckedType` registry, and runs
any registered assumptions.  Parameters without a `CheckedType` annotation are
ignored.

> **Note:** Nested checked types (e.g. `list[Price]`) and variadic parameters
> (`*args`, `**kwargs`) are not yet validated automatically.

## How it works

1. `CheckedType.__new__` stores `(value → TypeAliasType, name → assumptions)`
   in a class-level registry dictionary.
2. `with_checked_assumptions` uses `inspect.signature` to bind call arguments
   to parameters, then calls `CheckedType.check_assumptions` for each one.

