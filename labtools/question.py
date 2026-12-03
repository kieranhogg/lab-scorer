"""Grade answers to a step's questions and decide when a question stops taking answers.

Boolean and choice questions take one answer, right or wrong. Text questions take any number
of tries. With reveal_after_attempts, the answer is shown after that many wrong tries and the
question settles with no points, so a student is never stuck on it.
Input that is not a valid answer, such as "maybe" for a boolean, raises ValueError and uses up nothing.
"""
from labtools.check import text_matches
from labtools.command import FALSE_WORDS, TRUE_WORDS, fill_captured
from labtools.state import read_answers, record_answer
from labtools.task import is_settled


def options(question: dict) -> list[str]:
    """Return the choices shown for a choice or boolean question, as text."""
    if question["type"] == "boolean":
        return ["True", "False"]
    return [str(option) for option in question.get("options") or []]


def answer_rules(question: dict) -> dict:
    """Return the text matcher for a text question. A plain answer is an exact match ignoring case."""
    answer = question["answer"]
    rules = answer if isinstance(answer, dict) else {"equals": str(answer), "normalise": {"ignore_case": True}}
    # Captured values let an answer depend on the student's environment, such as a generated port
    return {name: fill_captured(value) if isinstance(value, str) else value for name, value in rules.items()}


def reveal_text(question: dict) -> str:
    """Return the answer shown once a text question is revealed."""
    answer = question["answer"]
    text = question.get("reveal_answer") or (answer.get("equals") if isinstance(answer, dict) else answer)
    return fill_captured(str(text))


def grade(question: dict, raw: str) -> tuple[str | bool, bool]:
    """Return (the answer as stored, whether it is correct). Raises ValueError for input that is not an answer."""
    text = raw.strip()
    kind = question["type"]
    if kind == "boolean":
        word = text.lower()
        if not word or word not in TRUE_WORDS | FALSE_WORDS:
            raise ValueError("Answer true or false.")
        truth = word in TRUE_WORDS
        return truth, truth is question["answer"]
    if kind == "choice":
        choices = options(question)
        if text.isdigit() and 1 <= int(text) <= len(choices):
            value = choices[int(text) - 1]
        else:
            matches = [choice for choice in choices if choice.casefold() == text.casefold()]
            if not matches:
                listed = ", ".join(f"{number}) {choice}" for number, choice in enumerate(choices, start=1))
                raise ValueError(f"Pick one of {listed}.")
            value = matches[0]
        return value, value == str(question["answer"])
    if not text:
        raise ValueError("Type an answer.")
    return text, text_matches(text, answer_rules(question))


def submit(step: int, question: dict, raw: str) -> dict:
    """Grade an answer, save it and return the question's record.

    A settled question keeps the record it has, so the result shows its first outcome again.
    """
    current = read_answers().get(step, {}).get(question["id"])
    if current is not None and is_settled(question, current):
        return current
    value, correct = grade(question, raw)

    def update(old: dict | None) -> dict:
        # Another process may have settled it since the read above, so check again under the lock
        if old is not None and is_settled(question, old):
            return old
        record = {"value": value, "correct": correct}
        if question["type"] == "text":
            record["attempts"] = (old or {}).get("attempts", 0) + 1
            limit = question.get("reveal_after_attempts")
            if not correct and limit and record["attempts"] >= limit:
                record["revealed"] = True
        return record

    return record_answer(step, question["id"], update)


def status(question: dict, record: dict | None) -> str:
    """Return a short status for listings, such as correct or 2 tries."""
    if not record:
        return "not answered"
    if record.get("correct"):
        return "correct"
    if record.get("revealed"):
        return "answer revealed"
    if question["type"] != "text":
        return "incorrect"
    tries = record.get("attempts", 0)
    return f"{tries} {'try' if tries == 1 else 'tries'}, not correct yet"


def feedback(question: dict, record: dict | None) -> list[str]:
    """Return the lines shown after an answer: the outcome, the author's feedback, then what happens next."""
    if not record:
        return []
    if record.get("correct"):
        return ["✓ Correct", *filter(None, [fill_captured(question.get("feedback_on_correct", ""))])]
    lines = ["✗ Incorrect", *filter(None, [fill_captured(question.get("feedback_on_incorrect", ""))])]
    if record.get("revealed"):
        lines.append(f"The answer is: {reveal_text(question)}")
    elif question["type"] == "text":
        limit = question.get("reveal_after_attempts")
        if limit:
            left = limit - record.get("attempts", 0)
            lines.append(f"Try again. The answer is shown after {left} more wrong {'try' if left == 1 else 'tries'}.")
        else:
            lines.append("Try again.")
    return lines
