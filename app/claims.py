"""Numbers in Genie's reply text that its result table does not back (v2 Phase 8, part C). Pure.

Genie writes its reply in words after running the SQL, and the words can be wrong where the table is right.
This finds the numbers the reply states (not years, school-year labels or numbers from the question, as in
the evaluation's scorer, eval/run_eval.stated_numbers) and keeps those that no cell of the result matches at
the precision the reply states: "$882,047" matches 882047.0, "3.3%" matches 3.25 (rounded half up), "14%"
matches 14.21, and "14.21%" matches a share stored as 0.1421. A whole number may also be a bound, rounded
down or up ("above 30%" for 30.7). Also backed: numbers inside text cells ("Census Tract 4522"), the number
of rows (or a position up to it, as in a numbered list), and the difference or percent change between two
values of one column ("rose by 3,201"). Signs are ignored ("lost 6,859" for -6859), and a hedged round
number is held only to its own precision ("about 26,000" for 26,233). Ratios of two values count ("more than
13 times"). Not claims: numbers in a sentence that asks something ("Would you like the top 10?") and age
ranges ("children aged 5 to 17", the SAIPE definition). Anything else is shown to the reader as a number to
check. Measured on 749 stored evaluation replies before it was switched on (D-052).
"""

from __future__ import annotations

import re
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, Decimal, InvalidOperation

YEAR_IN_TEXT = re.compile(r"\b(?:19|20)\d{2}(?:-\d{2})?\b")  # 2024 or 2015-16, as in the scorer
NUMBER_IN_TEXT = re.compile(r"\d[\d,]*(?:\.\d+)?(?:\s+(?:thousand|million|billion)\b)?")
SCALES = {"thousand": 1_000, "million": 1_000_000, "billion": 1_000_000_000}
HEDGES = "about|around|nearly|almost|roughly|approximately|some|over|under|more than|less than"
HEDGE = re.compile(rf"\b(?:{HEDGES})\s+\$?$")  # just before a number: "about 26,000", "over $1"
AGE_RANGE = re.compile(r"\b(?:aged?|ages)\s+\d+\s*(?:to|-|–|and)\s*\d+", re.IGNORECASE)
QUESTION_SENTENCE = re.compile(r"[^.!?\n]*\?")
MAX_PAIRS = 200  # rows per column for differences; beyond this only direct matches count


def _decimal(text: str) -> Decimal | None:
    try:
        return Decimal(text.replace(",", ""))
    except InvalidOperation:
        return None


def _stated(match: str) -> tuple[Decimal, int] | None:
    """(value, decimals as written) for '1,257,315', '3.3' or '1.26 million'."""
    number, _, word = match.partition(" ")
    value = _decimal(number.strip())
    if value is None:
        return None
    decimals = len(number.split(".")[1]) if "." in number else 0
    word = word.strip()
    if word:
        scale = SCALES[word]
        value *= scale
        decimals -= len(str(scale)) - 1  # "1.26 million" is stated to the nearest 10,000
    return value, decimals


def _rounds_to(cell: Decimal, value: Decimal, decimals: int) -> bool:
    cell = abs(cell)  # "lost 6,859" states -6859 without its sign
    quantum = Decimal(1).scaleb(-decimals)
    modes = (ROUND_HALF_UP, ROUND_FLOOR, ROUND_CEILING) if decimals <= 0 else (ROUND_HALF_UP,)
    return any((cell / quantum).quantize(Decimal(1), rounding=mode) * quantum == value for mode in modes)


def _cells(columns: list[str], rows: list[list]) -> list[list[Decimal]]:
    """The numeric values of each column."""
    found = []
    for i in range(len(columns)):
        values = [_decimal(str(row[i])) for row in rows if i < len(row) and row[i] not in (None, "")]
        found.append([v for v in values if v is not None and v.is_finite()])
    return found


def _in_text_cells(rows: list[list]) -> set[str]:
    """Numbers written inside text cells, such as the 4522 of "Census Tract 4522"."""
    return {
        number.replace(",", "")
        for row in rows
        for cell in row
        if isinstance(cell, str) and _decimal(cell) is None
        for number in re.findall(r"\d[\d,]*(?:\.\d+)?", cell)
    }


def _derived(by_column: list[list[Decimal]]) -> list[Decimal]:
    """Differences and percent changes between two values of one column."""
    out = []
    for values in by_column:
        values = values[:MAX_PAIRS]
        for i, a in enumerate(values):
            for b in values[i + 1 :]:
                out.append(abs(b - a))
                if a:
                    out.append(abs((b - a) / a * 100))
                if b:
                    out.append(abs((a - b) / b * 100))
                    out.append(abs(a / b))  # "13 times"
                if a:
                    out.append(abs(b / a))
    return out


def _plain(match: str) -> str:
    return match.partition(" ")[0].rstrip(",")


def unbacked_numbers(text: str, question: str, columns: list[str], rows: list[list]) -> list[str]:
    """The numbers the reply states that the result does not back, as written in the reply."""
    if not text or not rows:
        return []
    asked = {_plain(m) for m in NUMBER_IN_TEXT.findall(question or "")}
    in_text = _in_text_cells(rows)
    by_column = _cells(columns, rows)
    direct = [v for values in by_column for v in values]
    derived = None  # computed only when a number is not matched directly
    unbacked = []
    plain_text = YEAR_IN_TEXT.sub(" ", text.replace("**", ""))
    plain_text = QUESTION_SENTENCE.sub(" ", AGE_RANGE.sub(" ", plain_text))  # offers, age ranges: no claims
    for found in NUMBER_IN_TEXT.finditer(plain_text):
        match = found.group().rstrip(",")  # "22201, the value" ends a number with the sentence's comma
        if _plain(match) in asked or match.replace(",", "") in in_text:
            continue
        stated = _stated(match)
        if stated is None:
            continue
        value, decimals = stated
        hedged = HEDGE.search(plain_text[max(0, found.start() - 20) : found.start()])
        if hedged and decimals <= 0 and value:  # "about 26,000" is stated to the nearest 1,000
            digits = str(int(value))
            decimals -= len(digits) - len(digits.rstrip("0"))
        if decimals == 0 and value == value.to_integral() and 0 < value <= len(rows):
            continue  # a count of the rows shown, or a position in a numbered list
        candidates = direct + [v * 100 for v in direct if abs(v) <= 1]
        if any(_rounds_to(c, value, decimals) for c in candidates):
            continue
        if derived is None:
            derived = _derived(by_column)
        if any(_rounds_to(c, value, decimals) for c in derived):
            continue
        unbacked.append(match.strip())
    return list(dict.fromkeys(unbacked))


def entry_note(entry: dict) -> str | None:
    """The note for one answer in the app's history, or None. Only whole results are checked: when the table
    was cut short, Genie may have written about rows the app never received."""
    rows = entry.get("rows") or []
    if entry.get("kind") != "answer" or entry.get("truncated") or (entry.get("row_total") or 0) > len(rows):
        return None
    text, question = entry.get("text") or "", entry.get("question") or ""
    return note(unbacked_numbers(text, question, entry.get("columns") or [], rows))


def note(numbers: list[str]) -> str | None:
    """A note under the reply naming the numbers to check, or None."""
    if not numbers:
        return None
    listed = ", ".join(numbers[:5]) + (" and more" if len(numbers) > 5 else "")
    return (
        f"Check against the table: the reply states {listed}, which the result table does not contain. "
        "The reply is written by AI after the query runs; the table is what the query returned."
    )
