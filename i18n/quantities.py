"""Exact quantities cross boundaries as ungrouped text. Only the source and renderer own a locale."""
from decimal import Decimal
import re
import unicodedata

from babel import Locale
from babel.numbers import get_currency_symbol, list_currencies

from i18n import langs

# In prose only the traditional codes ignore case. Extended codes can also be ordinary words.
CODES = list_currencies()
BASIC_CODE = r"(?i:USD|EUR|GBP)"
CURRENCY_CODE = r"(?<![a-zA-Z])(?:" + BASIC_CODE + "|(?-i:" + "|".join(sorted(CODES)) + r"))(?![a-zA-Z])"
_SYMBOLS = {c for label in Locale.parse("en").currency_symbols.values() for c in label if unicodedata.category(c) == "Sc"}
CURRENCY_SYMBOL = "[" + "".join(sorted(_SYMBOLS)) + "]"
CURRENCY_MARK = rf"(?:{CURRENCY_CODE}(?:\s*{CURRENCY_SYMBOL})?|{CURRENCY_SYMBOL}(?:\s*{CURRENCY_CODE})?)"
SPACES = "\u2009\u202f\u00a0"
_CURRENCY = {"EUR": "€", "USD": "$", "GBP": "£", "JPY": "¥"}


def price_spans(pattern, text, currency=""):
    """An extended code in prose needs independent support or a field containing only the quote."""
    for match in pattern.finditer(text):
        left, right = text[:match.start()].rstrip(), text[match.end():].lstrip()
        isolated = (not left or left.endswith("·")) and (not right or right.startswith("·"))
        if isolated or currency or re.search(CURRENCY_SYMBOL + "|" + BASIC_CODE, match.group()):
            yield match


def bound_marks(before, after, continuation):
    """A trailing uppercase phrase is not a second unit for an already denominated bound."""
    following = continuation.split(maxsplit=1)
    if (before in _SYMBOLS and currency_unit(before) != before and after in CODES
            and not re.fullmatch(BASIC_CODE, after) and following and following[0].isupper()):
        return before
    return " ".join(filter(None, (before, after)))


def currency_unit(*marks):
    """Combine the declared and printed units only when they agree. A symbol alone can be ambiguous."""
    codes = {m.upper() for m in marks if m and m.upper() in CODES}
    symbols = {m for m in marks if len(m) == 1 and unicodedata.category(m) == "Sc"}
    if len(codes) > 1 or len(symbols) > 1:
        return None
    code, symbol = next(iter(codes), ""), next(iter(symbols), "")
    if code and symbol and symbol not in get_currency_symbol(code, locale="en"):
        return None
    return code or {"€": "EUR", "£": "GBP"}.get(symbol, symbol)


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
    # The caller must isolate a field first. Ordinary spaces also occur in telephone numbers.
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
