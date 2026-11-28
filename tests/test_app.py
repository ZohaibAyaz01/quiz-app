import json
import os
import time
from datetime import datetime, timedelta

import pytest
from streamlit.testing.v1 import AppTest

APP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app.py")

QUIZ = {
    "questions": [
        {"question": "Capital of France?", "options": ["Paris", "Rome", "Berlin", "Madrid"], "correct": "A", "explanation": "x"},
        {"question": "Capital of Italy?", "options": ["Paris", "Rome", "Berlin", "Madrid"], "correct": "B", "explanation": "x"},
        {"question": "Capital of Spain?", "options": ["Paris", "Rome", "Berlin", "Madrid"], "correct": "D", "explanation": "x"},
    ]
}


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TEACHER_PASSWORD", "correct-horse")
    monkeypatch.delenv("GEMINI_API", raising=False)


def make_quiz(start_offset=-60, end_offset=3600, quiz=QUIZ, quiz_id="abc123"):
    os.makedirs("data/results", exist_ok=True)
    now = datetime.now()
    with open("data/latest_quiz.json", "w") as f:
        json.dump({
            "quiz_id": quiz_id,
            "quiz_text": json.dumps(quiz),
            "start_time": (now + timedelta(seconds=start_offset)).isoformat(),
            "end_time": (now + timedelta(seconds=end_offset)).isoformat(),
        }, f)


def student_app(name="Ali Khan"):
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.sidebar.selectbox[0].set_value("Student").run()
    if name:
        at.text_input[0].set_value(name).run()
    return at


def answer(at, picks):
    for radio, pick in zip(at.radio, picks):
        radio.set_value(pick)
    return at.run()


def texts(elements):
    return " | ".join(e.value for e in elements)


# ---------- student flow ----------

def test_name_is_required():
    make_quiz()
    at = student_app(name="")
    assert "Enter your name" in texts(at.info)
    assert len(at.radio) == 0


def test_scoring_uses_position_not_option_text():
    make_quiz()
    at = student_app()
    assert len(at.radio) == 3
    at = answer(at, ["Paris", "Rome", "Madrid"])
    at.button[0].click().run()
    assert "scored 3 / 3" in texts(at.success)


def test_partial_score():
    make_quiz()
    at = student_app()
    at = answer(at, ["Paris", "Berlin", "Berlin"])
    at.button[0].click().run()
    assert "scored 1 / 3" in texts(at.success)


def test_unanswered_questions_are_rejected():
    make_quiz()
    at = student_app()
    at.radio[0].set_value("Paris").run()
    at.button[0].click().run()
    assert "Answer all questions" in texts(at.error)
    assert not os.listdir("data/results")


def test_only_one_attempt_per_student_even_with_different_case():
    make_quiz()
    at = student_app("Ali Khan")
    at = answer(at, ["Paris", "Rome", "Madrid"])
    at.button[0].click().run()
    assert len(os.listdir("data/results")) == 1

    again = student_app("Ali Khan")
    assert "already submitted" in texts(again.info)
    assert len(again.radio) == 0

    other_case = student_app("ali khan")
    assert "already submitted" in texts(other_case.info)
    assert len(os.listdir("data/results")) == 1


def test_a_new_quiz_allows_a_new_attempt():
    make_quiz(quiz_id="quiz1")
    at = student_app()
    at = answer(at, ["Paris", "Rome", "Madrid"])
    at.button[0].click().run()

    make_quiz(quiz_id="quiz2")
    again = student_app()
    assert len(again.radio) == 3


def test_answers_after_end_time_are_not_saved():
    make_quiz(end_offset=3)
    at = student_app()
    at = answer(at, ["Paris", "Rome", "Madrid"])
    time.sleep(3.5)
    at.button[0].click().run()
    assert "expired" in texts(at.error)
    assert not os.listdir("data/results")


def test_quiz_not_started_and_expired():
    make_quiz(start_offset=600, end_offset=1200)
    assert "will start" in texts(student_app().error)
    make_quiz(start_offset=-1200, end_offset=-600)
    assert "expired" in texts(student_app().error)


def test_broken_quiz_is_reported_not_crashed():
    bad = {"questions": [{"question": "q", "options": ["same", "same", "x", "y"], "correct": "A", "explanation": "e"}]}
    make_quiz(quiz=bad)
    at = student_app()
    assert not at.exception
    assert "did not return a valid quiz" in texts(at.error)


def test_no_quiz_yet():
    at = student_app()
    assert "Quiz not created yet" in texts(at.warning)


def test_name_cannot_escape_the_results_folder():
    make_quiz()
    at = student_app("../../evil")
    at = answer(at, ["Paris", "Rome", "Madrid"])
    at.button[0].click().run()
    files = os.listdir("data/results")
    assert len(files) == 1 and files[0].startswith("results_evil_")
    assert not os.path.exists("../evil")


# ---------- teacher flow ----------

def teacher_app(password):
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.text_input[0].set_value(password).run()
    return at


def test_teacher_wrong_password_and_admin123():
    for bad in ["", "admin123", "wrong"]:
        at = teacher_app(bad)
        assert "Login successful" not in texts(at.success)


def test_teacher_locked_when_no_password_configured(monkeypatch):
    monkeypatch.delenv("TEACHER_PASSWORD")
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert "disabled" in texts(at.error)


def test_teacher_sees_only_current_quiz_results():
    make_quiz(quiz_id="current")
    os.makedirs("data/results", exist_ok=True)
    for qid, name, score in [("current", "Ali", 3), ("old", "Sara", 1)]:
        with open(f"data/results/results_{name.lower()}_{qid}.json", "w") as f:
            json.dump({"student_name": name, "quiz_id": qid, "score": score, "total": 3}, f)

    at = teacher_app("correct-horse")
    assert "Login successful" in texts(at.success)
    shown = at.table[0].value
    assert list(shown["Student"]) == ["Ali"]

    at.checkbox[0].check().run()
    assert sorted(at.table[0].value["Student"]) == ["Ali", "Sara"]


def test_malformed_results_file_does_not_crash_the_teacher_dashboard():
    make_quiz(quiz_id="current")
    os.makedirs("data/results", exist_ok=True)
    # A half written or hand edited file must be skipped, not raise KeyError
    with open("data/results/results_broken_current.json", "w") as f:
        f.write('{"student_name": "Broken"}')
    with open("data/results/results_rubbish_current.json", "w") as f:
        f.write("not json at all")

    at = teacher_app("correct-horse")
    assert not at.exception
    assert "did not return a valid quiz" not in texts(at.error)


def test_teacher_without_gemini_key_gets_a_warning_not_a_crash():
    at = teacher_app("correct-horse")
    assert not at.exception
    assert "GEMINI_API is not set" in texts(at.warning)


# ---------- quiz generation with a stand in Gemini client (no network) ----------

CALLS = []


class FakeResponse:
    text = "```json\n" + json.dumps(QUIZ) + "\n```"  # models sometimes wrap JSON in fences


class FakeModels:
    def generate_content(self, **kwargs):
        CALLS.append(kwargs)
        return FakeResponse()


class FakeClient:
    def __init__(self, api_key=None):
        self.models = FakeModels()


def test_generate_quiz_saves_a_valid_quiz(monkeypatch):
    import google.genai
    monkeypatch.setattr(google.genai, "Client", FakeClient)
    monkeypatch.setenv("GEMINI_API", "fake-key")
    CALLS.clear()

    at = teacher_app("correct-horse")
    at.text_input[1].set_value("Network security basics")
    from datetime import time as dtime
    at.time_input[1].set_value(dtime(23, 59))
    at.time_input[0].set_value(dtime(0, 0))
    at.button[0].click().run()

    assert "Quiz Generated Successfully" in texts(at.success)
    saved = json.load(open("data/latest_quiz.json"))
    assert len(saved["quiz_id"]) == 10
    assert len(json.loads(saved["quiz_text"])["questions"]) == 3

    call = CALLS[0]
    assert call["config"].response_mime_type == "application/json"
    assert "Network security basics" in call["contents"]
    assert "MATERIAL>>>" in call["contents"]
