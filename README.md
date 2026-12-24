# AssignmentHub

A web app for submitting assignments as PDFs. Built with Django and SQLite.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env              # then put a real key in .env
python manage.py migrate          # create the database tables
python manage.py createsuperuser  # create an administrator
python manage.py seed_demo        # optional: add sample data
python manage.py runserver        # open http://127.0.0.1:8000
```

## Tests

```bash
python manage.py test
```

## Simulated AI validator

The AI check is **pretend** for now. It looks only at the filename:

| Filename contains | Result |
|---|---|
| (anything else) | Valid, so officially submitted |
| `sim_invalid` | Not valid, so a teacher reviews it |
| `sim_uncertain` | Uncertain, so a teacher reviews it |
| `sim_lowconf` | Valid with low confidence, so a teacher reviews it |
| `sim_error` | The check crashes, so a teacher reviews it |

If the server stops during a check, run `python manage.py check_waiting`.

## Deadline reminders

```bash
python manage.py send_reminders
```

This reminds students who still need to upload work due within 3 days, and again
within 24 hours. Running it twice never sends the same reminder twice. On a real
website, a scheduler such as cron should run it every hour.

Emails are only printed in the terminal for now. Nothing is really sent.
