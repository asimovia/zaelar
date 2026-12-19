"""Exact quantities cross boundaries as ungrouped text. Only the source and renderer own a locale."""
from decimal import Decimal

from i18n import langs

SPACES = "\u2009\u202f\u00a0"
_CURRENCY = {"EUR": "€", "USD": "$", "GBP": "£", "JPY": "¥"}


def convention(code: str):
    # Falling back to English would silently change the scale of an unfamiliar source.
    base = (code or "").lower().replace("_", "-").split("-")[0]
    spec = langs.LANGUAGES.get(base)
    return spec.number_format if spec else None


def canonical(value) -> str:
    """Never round through float or through the ambient Decimal arithmetic context."""
    if isinstance(value, Decimal) and value.is_finite():
        return format(value, "f")
    if type(value) is int:
        return str(value)
    if isinstance(value, str):
        whole, dot, fraction = value.removeprefix("-").partition(".")
        if (value.isascii() and whole.isdigit() and (whole == "0" or not whole.startswith("0"))
                and (not dot or fraction.isdigit())):
            return value
    raise ValueError("Expected an exact finite quantity")


def parse(text: str, code: str) -> Decimal:
    """Read the entire numeric field under its declared convention, without borrowing a unit."""
    fmt = convention(code)
    if not fmt or not isinstance(text, str):
        raise ValueError("Missing source convention or figure")
    raw = text.strip()
    sign = raw[:1] if raw.startswith(("-", "−", "+")) else ""
    whole, dot, fraction = raw[len(sign):].partition(fmt["decimal"])
    # Ordinary spaces are safe only within a declared field. Prose may contain telephone numbers.
    for separator in fmt["group"] + SPACES + " ":
        if separator in whole:
            first, *groups = whole.split(separator)
            if not 1 <= len(first) <= 3 or any(len(group) != 3 for group in groups):
                raise ValueError("Invalid grouping")
            whole = first + "".join(groups)
            break
    if not whole.isdigit():
        raise ValueError("Invalid integer")
    digits = canonical(whole + ("." + fraction if dot else ""))
    return Decimal(("-" if sign in ("-", "−") else "") + digits)


def display(value, code: str) -> str:
    fmt = convention(code)
    return canonical(value).replace(".", fmt["decimal"] if fmt else ".")


def spoken(value, code: str, unit: str = "") -> str:
    label = display(value, code)
    fmt = convention(code)
    forms = fmt and fmt["symbols"].get(_CURRENCY.get(unit, unit))
    if forms:
        unit = forms[Decimal(canonical(value)).copy_abs() != 1]
    return f"{label} {unit}" if unit else label
