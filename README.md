# habit-tracker-api

A small REST API for tracking daily habits, built with FastAPI and SQLite. Create habits, check in once per day, and read streak statistics per habit. Runs fully offline; storage is one SQLite file.

## Setup (Mac)

```bash
git clone https://github.com/haresh-karanam/habit-tracker-api.git
cd habit-tracker-api
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run it

```bash
uvicorn main:app --reload
```

Then open http://127.0.0.1:8000/docs for the interactive API page (Swagger UI, generated from the code).

Tests (offline, no server needed):

```bash
pip install pytest
python -m pytest tests/ -q     # run the offline suite
```

## The API

| method | path | what it does |
|---|---|---|
| POST | `/habits` | create a habit (`{"name": "read 20 minutes"}`), returns its id |
| GET | `/habits` | list habits with check-in counts |
| GET | `/habits/{id}` | one habit plus its stats |
| DELETE | `/habits/{id}` | delete a habit and its check-ins |
| POST | `/habits/{id}/checkins` | check in a day (`{"day": "2026-12-14"}`), returns updated stats |
| GET | `/habits/{id}/stats` | total check-ins, current streak, longest streak, last 7 days |

Rules: names must be non-blank, one check-in per habit per day (a repeat returns 409, enforced by a UNIQUE constraint so a racing double submit cannot create two), future dates return 422, unknown habits return 404.

Real run against the live server (14 December 2026):

```
POST /habits {"name": "read 20 minutes"}        -> 201 {"id": 1, "name": "read 20 minutes"}
POST /habits/1/checkins {"day": "2026-12-13"}   -> 201 {"habit_id": 1, "day": "2026-12-13", "stats": {...current_streak: 1...}}
POST /habits/1/checkins {"day": "2026-12-14"}   -> 201 {...current_streak: 2, longest_streak: 2, last_7_days: 2}
POST /habits/1/checkins {"day": "2026-12-14"}   -> 409 (duplicate)
GET  /habits/1/stats                            -> {"total_checkins": 2, "current_streak": 2, "longest_streak": 2, "last_7_days": 2}
```

## Page through the habit list

`GET /habits` without query parameters still returns the whole list in the original response format. For a page, request `GET /habits?limit=2`, then pass the returned `next_after_id` as `after_id` on the next request. Keep requesting pages until the cursor is `null`.

```bash
curl 'http://127.0.0.1:8000/habits?limit=2'
# If the response returns next_after_id: 2:
curl 'http://127.0.0.1:8000/habits?limit=2&after_id=2'
```

Page size is 1–100, or 25 if you supply only `after_id`. Results are sorted by habit ID. The cursor is an exclusive lower bound and still works if the habit at that ID is deleted. This is a live list, not a snapshot: newly created habits can appear on later pages. An empty or final page returns `null` as its next cursor. Check-in counts are included on every page.

The assistant tested this update on 19 December 2026 on Linux with Python 3.10.12, using isolated SQLite databases. The API is intended for local use and does not have authentication.

## How the streaks work

The date arithmetic lives in `streaks.py` as pure functions, unit-tested without the web layer. Current streak counts consecutive done days ending today, or ending yesterday if today is not checked in yet (the day is still in progress); a gap before that resets it to zero. Longest streak is the best run anywhere in the history.

Honest caveat: streaks use the server's local calendar, so a check-in near midnight in another timezone lands on the server's date.

## Files

| file | what it does |
|---|---|
| `main.py` | the FastAPI app: routes, validation, SQLite storage |
| `streaks.py` | streak arithmetic as pure functions |
| `tests/test_streaks.py` | 7 unit tests for the streak math (gaps, ties, double check-ins) |
| `tests/test_api.py` | HTTP tests against temporary databases: routes, validation and pagination |
| `requirements.txt` | fastapi, uvicorn, httpx (httpx is for the test client) |

## Assistance and attribution

This project was created with the help of an AI assistant (Instinct), which wrote the code, tests and this README from the brief "make new projects", and ran and verified everything quoted here on 14 December 2026 (Linux, Python 3.10, FastAPI 0.162): the test suite and a live-server smoke run. Say that plainly if asked. Before presenting it, run the server, drive it from `/docs`, read `streaks.py` and `main.py` until you can explain each step, and change something to see what breaks. Do not claim work you cannot explain.

Code: your own to licence as you choose.
