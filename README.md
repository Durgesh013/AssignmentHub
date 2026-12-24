# AssignmentHub

A web app for submitting college assignments as PDFs. An automatic check looks at
each submission first, and teachers review only the ones that need a person.

Built with Python, Django, Bootstrap and SQLite.

> **The AI check is simulated.** It looks only at the filename and never reads the PDF.

## What it does

- **Students** upload PDFs, see the check's result, resubmit or dispute returned work,
  get deadline reminders, and view marks and feedback.
- **Teachers** publish assignments with a question PDF, track the class, review
  uncertain or disputed work, give marks and export them as CSV.
- **Administrators** manage people, classes, subjects and enrollments.

The check only decides whether work is acceptable. Teachers always give the marks.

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

`seed_demo` prints the usernames and password of the sample accounts. The password is
public, so the command refuses to run unless `DEBUG=True`.

## Commands

| Command | What it does |
|---|---|
| `python manage.py runserver` | Starts the website on your computer |
| `python manage.py test` | Runs all the tests |
| `python manage.py send_reminders` | Reminds students about work due within 3 days and 24 hours |
| `python manage.py check_waiting` | Finishes checks that were interrupted |

`send_reminders` never repeats a reminder, so a scheduler such as cron can run it every
hour. For now, emails are printed in the terminal and not really sent.

## Simulated AI check

| Filename contains | Result |
|---|---|
| (anything else) | Valid, so officially submitted |
| `sim_invalid` | Not valid, so a teacher reviews it |
| `sim_uncertain` | Uncertain, so a teacher reviews it |
| `sim_lowconf` | Valid with low confidence, so a teacher reviews it |
| `sim_error` | The check crashes, so a teacher reviews it |

To connect a real AI, write a class like the one in `validation/simulated.py`, following
the shape in `validation/base.py`. Then change `VALIDATOR` in `config/settings.py`.

## Where things are

| Folder | Contents |
|---|---|
| `config/` | Settings and the main list of web addresses |
| `accounts/` | Users, roles, login and dashboards |
| `academics/` | Classes, subjects, teaching and enrollments |
| `assignments/` | Assignments, question PDFs and criteria |
| `submissions/` | Uploads, review and disputes. All status rules are in `services.py` |
| `validation/` | The automatic check |
| `grading/` | Marks, feedback and CSV export |
| `notifications/` | Deadline reminders |
| `templates/` | The HTML pages |
| `tests/` | Tests that cover the whole app |
| `media/` | Uploaded PDFs. Private, and never saved in Git |

## Before putting it online

This version is for use on your own computer. A real website also needs `DEBUG=False`,
HTTPS, a proper web server, backups, real email, limits on login attempts, a way for
people to change their own password, and no demo accounts.
