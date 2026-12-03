import pytest

from labtools import check, question, score
from labtools import next as next_cmd
from labtools.state import (
    read_answers,
    read_passed,
    read_step,
    save_captured,
    write_step,
)
from labtools.task import get_lab, get_questions, unanswered_required

LAB = """
steps:
  - id: one
    title: One
    instructions: i
    points: 10
    questions:
      - {id: port, type: choice, prompt: "Port?", options: ["22", "80"], answer: "80", points: 5,
         feedback_on_correct: "Yes", feedback_on_incorrect: Look again}
      - {id: drops, type: boolean, prompt: "Drops?", answer: false, required: false, points: 2}
      - {id: path, type: text, prompt: "Path?", answer: /etc/nginx/nginx.conf, reveal_after_attempts: 2, points: 3}
  - id: two
    title: Two
    instructions: i
    checks:
      - {id: c, run: "true", expect: {exit_code: 0}, feedback_on_fail: nope}
    questions:
      - {id: free, type: text, prompt: "Anything?", answer: {matches: "^ok"}, reveal_answer: ok then}
  - {id: three, title: Three, instructions: i}
"""


@pytest.fixture(autouse=True)
def lab(lab_file):
    lab_file(LAB)


def q(step, number):
    return get_questions(step)[number]


@pytest.mark.parametrize("raw, value, correct", [("2", "80", True), ("80", "80", True), (" 1 ", "22", False)])
def test_choice_takes_a_number_or_the_option_text(raw, value, correct):
    assert question.grade(q(0, 0), raw) == (value, correct)


@pytest.mark.parametrize("raw", ["3", "443", ""])
def test_choice_rejects_an_unknown_option(raw):
    with pytest.raises(ValueError, match="Pick one of"):
        question.grade(q(0, 0), raw)


@pytest.mark.parametrize("raw, correct", [("no", True), ("False", True), ("yes", False), ("1", False)])
def test_boolean_reads_true_and_false_words(raw, correct):
    assert question.grade(q(0, 1), raw)[1] is correct


@pytest.mark.parametrize("raw", ["", "maybe"])
def test_boolean_rejects_other_words(raw):
    with pytest.raises(ValueError, match="true or false"):
        question.grade(q(0, 1), raw)


def test_plain_text_answer_ignores_case_and_spaces():
    assert question.grade(q(0, 2), "  /ETC/nginx/nginx.conf ")[1]


def test_text_answer_can_use_text_rules():
    assert question.grade(q(1, 0), "ok thanks")[1]
    assert not question.grade(q(1, 0), "not ok")[1]


def test_text_answer_can_use_a_captured_value(lab_file):
    lab_file("""
steps:
  - id: one
    title: One
    instructions: i
    questions:
      - {id: port, type: text, prompt: "Port?", answer: "${captured.port}"}
""")
    save_captured({"port": 8123})
    assert question.grade(get_questions(0)[0], "8123")[1]


def test_invalid_input_records_nothing():
    with pytest.raises(ValueError):
        question.submit(0, q(0, 0), "443")
    assert read_answers() == {}


def test_choice_takes_one_answer_even_when_wrong():
    first = question.submit(0, q(0, 0), "22")
    again = question.submit(0, q(0, 0), "80")
    assert first == again == {"value": "22", "correct": False}
    assert question.feedback(q(0, 0), again) == ["✗ Incorrect", "Look again"]


def test_text_retries_until_correct():
    question.submit(1, q(1, 0), "nope")
    record = question.submit(1, q(1, 0), "ok")
    assert record == {"value": "ok", "correct": True, "attempts": 2}


def test_text_reveals_after_the_limit_and_settles():
    first = question.submit(0, q(0, 2), "/etc/nginx.conf")
    assert "after 1 more wrong try" in question.feedback(q(0, 2), first)[-1]
    revealed = question.submit(0, q(0, 2), "/etc/nginx/conf")
    assert revealed["revealed"]
    assert question.feedback(q(0, 2), revealed)[-1] == "The answer is: /etc/nginx/nginx.conf"
    # A settled question ignores later answers, even a correct one
    assert question.submit(0, q(0, 2), "/etc/nginx/nginx.conf") == revealed


def test_reveal_answer_is_shown_for_rule_answers():
    assert question.reveal_text(q(1, 0)) == "ok then"


def test_text_without_a_limit_never_reveals():
    for _ in range(5):
        record = question.submit(1, q(1, 0), "nope")
    assert "revealed" not in record
    assert question.feedback(q(1, 0), record)[-1] == "Try again."


def test_only_required_unsettled_questions_block():
    assert unanswered_required(0) == ["port", "path"]
    question.submit(0, q(0, 0), "22")
    assert unanswered_required(0) == ["path"]
    question.submit(0, q(0, 2), "x")
    question.submit(0, q(0, 2), "y")
    assert unanswered_required(0) == []


def test_next_blocks_until_required_questions_are_settled(capsys):
    next_cmd.main()
    assert read_step() == 0
    assert "Answer port, path first" in capsys.readouterr().out
    question.submit(0, q(0, 0), "80")
    question.submit(0, q(0, 2), "/etc/nginx/nginx.conf")
    next_cmd.main()
    assert read_step() == 1


def test_check_runs_checks_but_does_not_pass_until_answered(capsys):
    write_step(1)
    check.main()
    out = capsys.readouterr().out
    assert "PASS" in out
    assert "Answer free to finish this step" in out
    assert read_step() == 1
    assert 1 not in read_passed()
    question.submit(1, q(1, 0), "ok")
    check.main()
    assert read_step() == 2


def test_free_progression_skips_the_question_gate(lab_file):
    lab_file("progression: free\n" + LAB)
    next_cmd.main()
    assert read_step() == 1


def test_score_counts_correct_answers_and_not_revealed_ones():
    # Step 10 + port 5 + drops 2 + path 3 + free 0
    assert score.compute_score(get_lab()) == (0, 20)
    question.submit(0, q(0, 0), "80")
    question.submit(0, q(0, 1), "false")
    question.submit(0, q(0, 2), "a")
    question.submit(0, q(0, 2), "b")
    assert score.compute_score(get_lab()) == (7, 20)
