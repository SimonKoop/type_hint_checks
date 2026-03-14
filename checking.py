from functools import wraps
import inspect
from typing import TypeAliasType, Any, Self, Union, Callable
try:
    from typing import TypeForm  # 3.15+  (see https://peps.python.org/pep-0747/)
except ImportError:
    type TypeForm = Any

class CheckedType:
    """Factory for creating named type aliases with associated runtime validation assumptions.

    ``CheckedType`` behaves like a constructor but actually returns a
    :class:`~typing.TypeAliasType` so it can be used as a regular type annotation.
    Alongside the alias it registers one or more *assumption* callables that are
    invoked by :func:`with_checked_assumptions` whenever a value of that type is
    passed to a decorated function.

    The registry is a class-level dictionary keyed by the alias name, so aliases
    must have unique names within a program.

    Example::

        def non_negative(value, name):
            if value < 0:
                raise ValueError(f"{name} must be non-negative")

        Price = CheckedType('Price', float, non_negative)
    """
    _checked_type_registry: dict[str, list[Callable]] = {}  # class variable :)
    def __new__(cls, name:str, value:TypeForm, *assumptions:Callable, type_params:tuple[TypeForm, ...]=())->TypeAliasType:
        """Create a new named type alias and register its assumptions.

        Parameters
        ----------
        name:
            The name of the type alias.  Used as the key in the registry and
            displayed in error messages.
        value:
            The underlying type (e.g. ``float``, ``str``, ``list[int]``).
        *assumptions:
            Zero or more callables with signature ``(value: Any, name: str) -> None``
            that raise an exception when the value violates a constraint.
        type_params:
            Optional generic type parameters forwarded to
            :class:`~typing.TypeAliasType`.

        Returns
        -------
        TypeAliasType
            The newly created type alias (not a ``CheckedType`` instance).
        """
        assumptions = list(assumptions)
        annotation = TypeAliasType(name, value, type_params=type_params)
        cls._checked_type_registry[name] = assumptions
        return annotation
    
    @classmethod
    def check_assumptions(cls, annotation:TypeForm, value:Any)->None:
        """Run all registered assumptions for *annotation* against *value*.

        If *annotation* is not a registered ``CheckedType`` alias this is a
        no-op, so it is safe to call for arbitrary annotations.

        Parameters
        ----------
        annotation:
            The type annotation found on a function parameter.
        value:
            The runtime value to validate.

        Raises
        ------
        Exception
            Whatever the failing assumption callable raises (typically
            :exc:`ValueError`).
        """
        maybe_assumption_list = cls.get(annotation)
        for assumption in maybe_assumption_list:
            assumption(value, str(annotation))

    @classmethod
    def register_assumption(cls, annotation:TypeAliasType, assumption:Callable)->None:
        """Add an assumption to an already-registered ``CheckedType`` alias.

        Parameters
        ----------
        annotation:
            An existing ``CheckedType`` alias (a :class:`~typing.TypeAliasType`).
        assumption:
            A callable with signature ``(value: Any, name: str) -> None`` that
            raises when the constraint is violated.
        """
        assumptions = cls._checked_type_registry.setdefault(annotation.__name__, list())
        assumptions.append(assumption)
    
    @classmethod
    def get(cls, annotation:Union[str, Self])->list[Callable]:
        """Return the list of assumptions registered for *annotation*.

        Parameters
        ----------
        annotation:
            Either a ``CheckedType`` alias or its string name.

        Returns
        -------
        list[Callable]
            The registered assumptions, or an empty list if *annotation* is
            not a known ``CheckedType``.
        """
        annotation = str(annotation)
        return cls._checked_type_registry.get(annotation, [])


def with_checked_assumptions(fun: Callable)->Callable:
    """Decorator that enforces ``CheckedType`` assumptions on function arguments.

    At call time, each positional and keyword argument is matched to its
    annotated parameter.  If the annotation is a registered ``CheckedType``
    alias, all associated assumption callables are executed against the
    argument value before the original function body runs.

    Parameters that are not annotated, or whose annotation is not a
    ``CheckedType``, are passed through without any checks.

    Parameters
    ----------
    fun:
        The function to wrap.

    Returns
    -------
    Callable
        A wrapper with the same signature as *fun* that performs assumption
        checks before delegating to *fun*.

    Example::

        @with_checked_assumptions
        def apply_discount(price: Price, discount: Discount) -> Price:
            return (1.0 - discount) * price
    """
    signature = inspect.signature(fun)
    @wraps(fun)
    def checkified_function(*args, **kwargs):
        # perform all assumption checks specified by CheckedType annotations
        # TODO allowing for things like list[some_checked_type] and varargs etc. would take som extra work here.
        bound_arguments = signature.bind(*args, **kwargs)
        for key, value in bound_arguments.arguments.items():
            corresponding_type_hint = signature.parameters[key].annotation
            CheckedType.check_assumptions(corresponding_type_hint, value)
        return fun(*args, **kwargs)   # TODO maybe implement check of return type too
    return checkified_function


# example
if __name__ == '__main__':
    def non_negative(value: Any, name:str):
        if value < 0:
            raise ValueError(f"{name} should be non-negative, but got {value} < 0.\n")
    
    def in_unit_interval(value: Any, name:str):
        if not 0 <= value <= 1:
            raise ValueError(f"{name} should be between 0 and 1, but got {value}\n")
    
    Price: TypeAliasType = CheckedType('Price', float, non_negative)
    Discount: TypeAliasType = CheckedType('Discount', float, in_unit_interval)

    @with_checked_assumptions
    def apply_discount(price: Price, discount: Discount)->Price:  # unfortunately, static type checkers might whine about this.
        return (1. - discount) * price

    print(f"{apply_discount(200, .5)=}")
    try:
        print(f"{apply_discount(-100, .2)=}")
    except ValueError as e:
        print(e)
    try:
        print(f"{apply_discount(200, 50)=}")
    except ValueError as e:
        print(e)

    # alternative approach that doesn't make static type checkers complain:
    type AlternativePrice = float
    type AlternativeDiscount = float
    CheckedType.register_assumption(AlternativePrice, non_negative)
    CheckedType.register_assumption(AlternativeDiscount, in_unit_interval)

    @with_checked_assumptions
    def alternative_apply_discount(price: AlternativePrice, discount: AlternativeDiscount)->AlternativePrice:
        return (1. - discount) * price

    print(f"{alternative_apply_discount(200, .5)=}")
    try:
        print(f"{alternative_apply_discount(-100, .2)=}")
    except ValueError as e:
        print(e)
    try:
        print(f"{alternative_apply_discount(200, 50)=}")
    except ValueError as e:
        print(e)
