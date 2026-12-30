# Richmond Trees admin

The staff app for adoption requests, plantings and tree maintenance. It runs at
https://admin.richmondtrees.org. It replaced a Rails app in December 2026 and still uses that
app's database tables. The last version of the Rails code is commit `3bbbfe1`.

- Django 5.2 LTS, PostgreSQL, and server-rendered pages
- [Datastar](https://data-star.dev) for the parts that update without a page reload
- Bootstrap 3.4.1 styles only (no jQuery and no Bootstrap JavaScript)
- No JavaScript build step: Datastar 1.0.5 and Bootstrap are in `tracker/static/vendor`

## Run it locally

```sh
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
| `GOOGLE_GEOCODE_KEY` | for maps | Used by the server to find an address's coordinates. Website restrictions would block it. |
| `BACKUP_PUBLIC_KEY`, `BACKUP_BUCKET`, `BACKUP_ACCESS_KEY`, `BACKUP_SECRET_KEY` | for backups | See [Backups](#backups). `BACKUP_ENDPOINT` defaults to Google Cloud Storage. |
| `BACKUP_ALERT_EMAIL` | no | Gets an email when a backup fails |
| `DEBUG` | no | `1` for local development only |

Without `DEBUG=1`, the app expects to run behind a proxy that handles HTTPS and sets
`X-Forwarded-Proto` and `X-Forwarded-For`, as Heroku and Cloud Run do. The
`Dockerfile` is for hosts that run containers.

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

## Deploy

The app runs on Heroku as `richmond-trees-admin`, on the heroku-26 stack with the
`heroku/python` buildpack. Heroku uses `Procfile` and `.python-version`. Deploy `master` with:

```sh
git push https://git.heroku.com/richmond-trees-admin.git master:main
```

Each deploy runs `migrate --fake-initial` before the new version starts. If a deploy goes
wrong, `heroku rollback --app richmond-trees-admin` returns to the release before it, but
does not undo database migrations.

Afterwards, the System page in the app tests email, Google Maps and the backups.

## Backups

Heroku keeps its own daily backups for a week. In addition, `python manage.py backup` runs every
night through Heroku Scheduler. It dumps the database, checks the dump, encrypts it with
[age](https://age-encryption.org) and stores it in a Google Cloud Storage bucket.

Only the public key is on Heroku. Without the private key, which only the owner has, nobody can
open a backup, and a lost key can't be replaced. The app can add backups but can't change or
delete them.

### Set it up

1. Make the key pair on your own computer with `age-keygen -pq=false -o backup-key.txt`. (The
   library the app uses can't read age's newer post-quantum keys.) Keep the file in a password
   manager and in a second place offline. The `age1...` line in it is the public key.
2. Create the bucket and an account that can only add and read files. In Google Cloud Shell:

   ```sh
   PROJECT=your-project BUCKET=your-bucket
   ACCOUNT=trees-backup@$PROJECT.iam.gserviceaccount.com
   gcloud config set project $PROJECT
   gcloud storage buckets create gs://$BUCKET --location=us-east1 \
     --uniform-bucket-level-access --public-access-prevention --retention-period=90d
   gcloud iam service-accounts create trees-backup
   for ROLE in objectCreator objectViewer; do
     gcloud storage buckets add-iam-policy-binding gs://$BUCKET \
       --member=serviceAccount:$ACCOUNT --role=roles/storage.$ROLE
   done
   gcloud storage hmac create $ACCOUNT   # prints the access key and the secret key
   ```

3. Set the `BACKUP_` variables on Heroku.
4. Add Heroku Scheduler, with a daily job that runs `python manage.py backup`.

### Restore one

Download a file from the bucket, then decrypt it and restore it into an empty database:

```sh
age --decrypt -i backup-key.txt -o trees.dump richmond-trees-DATE.dump.age
createdb trees_restored
pg_restore --no-owner -d trees_restored trees.dump   # needs PostgreSQL 18's pg_restore
```

Do this every few months, to be sure that the key and the backups still work.

## Where things are

| File | Contents |
| --- | --- |
| `tracker/models.py` | The seven tables |
| `tracker/records.py` | Report searches |
| `tracker/exports.py` | CSV exports |
| `tracker/auth.py`, `tracker/authlogic.py` | Sign-in rules and Rails password hashes |
| `tracker/geocoding.py` | Address lookup |
| `tracker/backups.py` | Encrypted off-site backups |
| `tracker/views/system.py` | The System page, which tests email, Google Maps and backups |
| `tracker/views/` | Pages |

Deleting an adoption request, planting, maintenance record or note only hides it. The row
stays in the database with `ignore` set.
