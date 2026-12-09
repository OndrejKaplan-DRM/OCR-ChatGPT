"""Non-destructive checks on context and visually ambiguous identifiers."""

import re
from datetime import date

DATE = re.compile(r"(?<!\d)([0-9]{1,2})\.\s*([0-9]{1,2})\.\s*([0-9]{4})(?!\d)")
ICO = re.compile(r"\bIČO\s*[:=]?\s*([0-9]{8})\b", re.IGNORECASE)
IBAN = re.compile(r"\bIBAN\s*[:=]?\s*((?:CZ|SK)[0-9A-Z ]+)\s*$", re.IGNORECASE)
CODE = re.compile(r"(?<!\w)[a-zA-Z0-9]+(?:[-/][a-zA-Z0-9]+)*(?!\w)")


def _reasons(text):
    for day, month, year in DATE.findall(text):
        try:
            date(int(year), int(month), int(day))
        except ValueError:
            yield "Datum obsahuje neplatný den nebo měsíc."
            break

    for number in ICO.findall(text):
        checksum = sum(int(ch) * weight for ch, weight in zip(number[:7], range(8, 1, -1)))
        if int(number[-1]) != (11 - checksum % 11) % 10:
            yield "Nesouhlasí kontrolní číslice IČO."
            break

    iban = IBAN.search(text)
    if iban:
        number = iban[1].replace(" ", "").upper()
        if (len(number) != 24 or not number[2:].isdigit()
                or int(number[4:] + "".join(str(ord(c) - 55) for c in number[:2]) + number[2:4]) % 97 != 1):
            yield "Český nebo slovenský IBAN neprošel kontrolou délky a kontrolních číslic."

    for token in CODE.findall(text):
        chars = token.replace("-", "").replace("/", "")
        if (len(chars) >= 4 and any(c.isdigit() for c in chars)
                and any(c.isalpha() for c in chars) and all(c in "0123456789OoIiLl" for c in chars)):
            yield "Kód obsahuje zaměnitelná písmena a číslice (O/0 nebo I/l/1). Ověřte jej na předloze."
            break


def check_context(lines):
    for line in lines:
        flags = list(_reasons(line["text"]))
        line["context_checks"] = flags
        if flags:
            line["reasons"].extend(flags)
            line["status"] = "review"
