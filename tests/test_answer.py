import sys

import pytest

from labtools import answer
from labtools.state import read_answers, write_step

LAB = """
steps:
  - id: one
    title: One
    instructions: i
    questions:
      - {id: port, type: choice, prompt: "Which port?", options: ["22", "80"], answer: "80", feedback_on_correct: Spot on}
      - {id: path, type: text, prompt: "Which path?", answer: /etc/nginx/nginx.conf, required: false}
  - {id: two, title: Two, instructions: i}
"""


@pytest.fixture(autouse=True)
def lab(lab_file):
    lab_file(LAB)


def run(monkeypatch, capsys, *args) -> str:
    monkeypatch.setattr(sys, "argv", ["answer", *args])
    answer.main()
    return capsys.readouterr().out


def test_lists_questions_with_their_options(monkeypatch, capsys):
    out = run(monkeypatch, capsys)
    assert "1. port (required) · not answered" in out
    assert "1) 22   2) 80" in out
    assert "2. path (optional)" in out


def test_answers_by_position(monkeypatch, capsys):
    out = run(monkeypatch, capsys, "1", "2")
    assert "✓ Correct" in out
    assert "Spot on" in out
    assert "Run `check` to finish this step" in out
    assert read_answers()[0]["port"]["correct"]


def test_answers_by_id_and_joins_words(monkeypatch, capsys):
    run(monkeypatch, capsys, "path", "/etc/nginx/nginx.conf")
    assert read_answers()[0]["path"]["value"] == "/etc/nginx/nginx.conf"


def test_invalid_input_explains_and_records_nothing(monkeypatch, capsys):
    out = run(monkeypatch, capsys, "port", "443")
    assert "Pick one of 1) 22, 2) 80" in out
    assert read_answers() == {}


def test_unknown_question(monkeypatch, capsys):
    assert "No question 9" in run(monkeypatch, capsys, "9", "x")


def test_step_without_questions(monkeypatch, capsys):
    write_step(1)
    assert "No questions" in run(monkeypatch, capsys)
