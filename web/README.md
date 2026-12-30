# Richmond Trees admin, in Django

The Django version of the Rails app in the parent folder. It uses the same database
tables, so it can start on a copy of the Rails database without converting any data.

- Django 5.2 LTS, PostgreSQL, and server-rendered pages
- [Datastar](https://data-star.dev) for the parts that update without a page reload
- Bootstrap 3.4.1 styles only (no jQuery and no Bootstrap JavaScript)
- No JavaScript build step: Datastar 1.0.5 and Bootstrap are in `tracker/static/vendor`

## Run it locally

```sh
cd web
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
createdb richmond_trees
export DEBUG=1 DATABASE_URL=postgres://localhost/richmond_trees
python manage.py migrate
python manage.py createsuperuser   # the first user; add others in the app
python manage.py runserver
```

With `DEBUG=1` and no `SMTP_HOST`, emails are printed in the terminal.

Run the tests with `python manage.py test`, and the linter with `ruff check .`.

## Settings

| Variable | Needed | Purpose |
| --- | --- | --- |
| `SECRET_KEY` | yes | A long random string. Changing it signs everyone out. |
| `DATABASE_URL` | yes | `postgres://user:password@host/name?sslmode=require` |
| `ALLOWED_HOSTS` | yes | The app's host names, separated by commas |
| `SMTP_HOST`, `SMTP_USERNAME`, `SMTP_PASSWORD` | yes | For activation and password emails. `SMTP_PORT` defaults to 587. |
| `GOOGLE_MAPS_API_KEY` | for maps | Used in the browser, so restrict it to the app's host name |
| `GOOGLE_GEOCODE_KEY` | for maps | Used by the server to find an address's coordinates |
| `DEBUG` | no | `1` for local development only |

These are the Rails app's variables in capitals, apart from `SECRET_KEY`, `ALLOWED_HOSTS`
and `DATABASE_URL`.

Without `DEBUG=1`, the app expects to run behind a proxy that handles HTTPS and sets
`X-Forwarded-Proto` and `X-Forwarded-For`, as Heroku and Cloud Run do. Heroku uses
`Procfile` and `.python-version`; the `Dockerfile` is for hosts that run containers.

## Start from the Rails database

Restore a dump of the Rails database into the new one, then run this once:

```sh
python manage.py migrate --fake-initial
```

`--fake-initial` sees that the tables exist and leaves them alone. The command only adds
Django's own tables (`django_*` and `auth_*`).

People keep their usernames and passwords. A password hash from Rails is checked as Rails
did it, then replaced with a Django hash the first time that person signs in.
After that, the Rails app no longer accepts that password on the same database, so give
Django its own copy.

## Run it on Heroku

This makes a second Heroku app next to the Rails one, with its own database. The Rails app
is only read from. Replace `NEW` and `RAILS` with the two app names.

```sh
heroku create NEW --stack heroku-26 --no-remote
heroku addons:create heroku-postgresql:essential-0 --app NEW --wait
heroku config:set --app NEW PGSSLMODE=require SECRET_KEY="$(openssl rand -hex 32)" \
  ALLOWED_HOSTS=NEW-0123456789ab.herokuapp.com   # the host name that the first command printed

# Copy the data. This replaces everything in NEW's database.
heroku pg:copy RAILS::DATABASE_URL DATABASE_URL --app NEW --confirm NEW

# Deploy only this folder, from the top of the repository
git push https://git.heroku.com/NEW.git "$(git subtree split --prefix web)":refs/heads/main
heroku ps:type web=basic --app NEW
```

Then set the email and Google variables above, using the values from the Rails app
(`heroku config --app RAILS`).

Each deploy runs `migrate --fake-initial` before the new version starts. After copying the
data again, run it by hand: `heroku run --app NEW python manage.py migrate --fake-initial`.

## Where things are

| File | Contents |
| --- | --- |
| `tracker/models.py` | The seven tables |
| `tracker/records.py` | Report searches |
| `tracker/exports.py` | CSV exports |
| `tracker/auth.py`, `tracker/authlogic.py` | Sign-in rules and Rails password hashes |
| `tracker/geocoding.py` | Address lookup |
| `tracker/views/system.py` | The System page, which tests email and Google Maps |
| `tracker/views/` | Pages |

Deleting an adoption request, planting, maintenance record or note only hides it. The row
stays in the database with `ignore` set.
