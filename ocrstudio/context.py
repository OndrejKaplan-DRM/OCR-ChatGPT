"""Non-destructive checks on context and visually ambiguous identifiers."""

import re
from datetime import date

DATE = re.compile(r"(?<!\d)([0-9]{1,2})\.\s*([0-9]{1,2})\.\s*([0-9]{4})(?!\d)")
ICO = re.compile(r"\bIČO\s*[:=]?\s*([0-9]{8})\b", re.IGNORECASE)
IBAN = re.compile(r"\bIBAN\s*[:=]?\s*((?:CZ|SK)[0-9A-Z ]+)\s*$", re.IGNORECASE)
CODE = re.compile(r"(?<!\w)[a-zA-Z0-9]+(?:[-/][a-zA-Z0-9]+)*(?!\w)")


DASH_NUMBER = re.compile(r"(?<![\w/])[-‐‑‒–—]\s*[0-9]+(?:[.,][0-9]+)?")
LABEL = re.compile(r"(IČO|IBAN)\s*[:=]?", re.IGNORECASE)


def _reasons(text):
    for match in DASH_NUMBER.finditer(text):
        yield f"U hodnoty „{match[0]}“ ověřte znaménko na výřezu. OCR může zaměnit matematické mínus za pomlčku nebo spojovník."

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
    # Pair standalone field labels with the closest value on the same baseline.
    labels = [line for line in lines if line.get("box") and LABEL.fullmatch(line["text"].strip())]
    prefixes = {}
    for label in labels:
        _, top, right, bottom = label["box"]
        height = max(1, bottom - top)
        nearby = [line for line in lines if line.get("box") and line["box"][0] >= right
                  and line["box"][0] - right < 30 * height
                  and min(bottom, line["box"][3]) - max(top, line["box"][1]) >= height / 2]
        if nearby:
            value = min(nearby, key=lambda line: line["box"][0])
            prefixes[id(value)] = label["text"] + " "

    for line in lines:
        flags = list(_reasons(prefixes.get(id(line), "") + line["text"]))
        if line.get("alternative"):
            for match in DASH_NUMBER.finditer(line["alternative"]):
                if not DASH_NUMBER.search(line["text"]):
                    flags.append(f"Druhý motor přečetl zápis „{match[0]}“. Ověřte znaménko na výřezu předlohy.")
                    break
        flags = list(dict.fromkeys(flags))
        line["context_checks"] = flags
        if flags:
            line["reasons"].extend(flags)
            line["status"] = "review"
