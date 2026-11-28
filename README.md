# Cybersecurity Quiz Platform

A Streamlit app where a teacher generates a timed multiple choice quiz with Gemini from a topic, text or an uploaded document, and students take it once and get scored.

## Setup

1. Install the requirements: `pip install -r requirements.txt`
2. Copy `.env.example` to `.env` and fill in both values.
3. Load the variables and run the app.

On Linux or macOS:

    export $(grep -v '^#' .env | xargs)
    streamlit run app.py

On Windows PowerShell:

    $env:GEMINI_API="your key"
    $env:TEACHER_PASSWORD="your password"
    streamlit run app.py

If TEACHER_PASSWORD is not set, teacher mode stays locked. If GEMINI_API is not set, quiz generation is turned off.

## How it works

- The teacher logs in, enters a topic (and optionally text or a PDF, TXT or DOCX file), picks a start and end time, and generates the quiz.
- Students enter their name and answer within the time window. Each student can submit once per quiz.
- Scores are saved as one file per student per quiz in `data/results`. The teacher sees the results for the current quiz and can download them as an Excel marks sheet.

## Tests

    pip install -r requirements-dev.txt
    python -m pytest tests

## Security notes

This project was reviewed and hardened. What was found and changed:

- Hardcoded teacher password: the password was written in the source code. It now comes from the TEACHER_PASSWORD environment variable, is compared in constant time, and teacher mode is disabled if it is not set.
- Merge conflict: an unresolved git conflict stopped the app from running. Both sides were identical, so one copy was kept.
- Path traversal in result file names: the student name was used directly in a file name. Names are now limited to letters, numbers and underscores, and results are saved in a fixed data folder.
- Spreadsheet formula injection: the same name cleaning stops names that start with = or + from becoming formulas in the exported Excel marks sheet.
- Prompt injection: uploaded text is fenced and limited in size before it goes to the model, and the quiz JSON is validated (four different options, answer must be A to D) before it is saved or shown.
- Weakened web protections: the dev container started Streamlit with CORS and XSRF protection switched off. Those flags were removed.
- Personal data in the repo: a real student result file and marks sheet were committed. They are now removed from the repo and ignored through .gitignore.
- Error handling: bare except blocks that hid real errors were replaced with logged, specific handling.
- Upload size: uploads are limited to 5 MB in `.streamlit/config.toml`.

Bugs fixed along the way:

- Students could take the same quiz again and again. Each student now has one attempt per quiz, enforced when the result file is created, so two submits at the same moment cannot both count.
- Scoring read the first character of the chosen option. If the AI wrote options without an "A:" prefix, every answer scored wrong. Scoring now uses the position of the option.
- The teacher results table mixed every past quiz together. It now shows the current quiz, with a checkbox to show all.
- The student name was optional and silently became Unknown. A name is now required.
- Moving to a new quiz kept old radio button answers. Answer keys now include the quiz id.
- The Excel download used a button inside a button, which breaks on Streamlit reruns. It now builds the file in memory and offers a direct download.
- `st.datetime_input` only exists in new Streamlit versions. Start and end times now use a date and a time input that work everywhere.
- Moved from the unsupported `google-generativeai` package to `google-genai`, and from `PyPDF2` to `pypdf`.

## Known limits

- Streamlit sessions are not a full login system, there is no rate limiting, and results are stored as local files. A real deployment would need proper accounts and a database.
- A student can type any name, so one person could use two names. The one attempt rule is per name.
- Two students with the same name, after cleaning, count as one student.
