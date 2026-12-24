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
