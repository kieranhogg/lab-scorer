"""Answer the current step's questions from the terminal.

`answer` lists the questions. `answer 1 80` or `answer default-port 80` answers one,
by its position in the list or by its id. A choice question takes the option number or its text.
"""
import sys

from rich.console import Console
from rich.markup import escape

from labtools.command import fill_captured
from labtools.question import feedback, options, status, submit
from labtools.state import read_answers, read_step, require_started
from labtools.task import get_questions, is_settled, unanswered_required

console = Console()


def find(questions: list[dict], wanted: str) -> dict | None:
    """Find a question by id, or by its 1-based position when no id matches."""
    for question in questions:
        if question["id"] == wanted:
            return question
    if wanted.isdigit() and 1 <= int(wanted) <= len(questions):
        return questions[int(wanted) - 1]
    return None


def describe(number: int, question: dict, record: dict | None) -> None:
    labels = ["required" if question.get("required", True) else "optional"]
    if question.get("points"):
        labels.append(f"{question['points']} points")
    console.print(f"[bold]{number}. {escape(question['id'])}[/bold] ({', '.join(labels)}) · {status(question, record)}")
    console.print(f"   {escape(fill_captured(question['prompt']))}")
    if question["type"] != "text":
        console.print("   " + "   ".join(f"{n}) {escape(choice)}" for n, choice in enumerate(options(question), start=1)))


def show_feedback(question: dict, record: dict) -> None:
    lines = feedback(question, record)
    colour = "green" if record.get("correct") else "red"
    console.print(f"[{colour} bold]{lines[0]}[/{colour} bold]")
    for line in lines[1:]:
        console.print(escape(line))


def main() -> None:
    if not require_started(console):
        return
    step = read_step()
    questions = get_questions(step)
    if not questions:
        console.print("No questions on this step.")
        return
    records = read_answers().get(step, {})
    args = sys.argv[1:]
    if not args:
        for number, listed in enumerate(questions, start=1):
            describe(number, listed, records.get(listed["id"]))
        console.print("Answer with `answer <number> <your answer>`.")
        return

    question = find(questions, args[0])
    if question is None:
        console.print(f"No question {escape(args[0])} on this step. Run `answer` to list them.")
        return
    if len(args) == 1:
        describe(questions.index(question) + 1, question, records.get(question["id"]))
        return
    try:
        record = submit(step, question, " ".join(args[1:]))
    except ValueError as error:
        console.print(escape(str(error)))
        return
    show_feedback(question, record)
    if question.get("required", True) and is_settled(question, record) and not unanswered_required(step):
        console.print("All required questions are done. Run `check` to finish this step.")


if __name__ == "__main__":
    main()
