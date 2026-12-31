# NUVORA

Hotel booking and management platform. The guest site, manager area and admin area share one database.

- **Frontend:** React, TypeScript, Vite and Tailwind, in `frontend/`
- **Backend:** Python and Flask, in `backend/`
- **Database:** PostgreSQL. Neon when `DATABASE_URL` is set, otherwise a local development database.

## Run it locally

Requires Node.js 22+ and Python 3.12+.

```
npm install
npm run setup      # installs frontend and backend dependencies
npm run db         # local database; keep this terminal open
```

If there is no `.env`, copy `.env.example` to `.env` and set `SECRET_KEY` to a long random value:
`python -c "import secrets; print(secrets.token_hex(32))"`

In a second terminal:

```
npm run migrate    # creates the tables
npm run seed       # demo data, for an empty database
npm run dev        # site on http://localhost:5173, API on port 5000
```

`npm start` instead builds the site and serves everything from http://localhost:5000.

## Demo accounts (local only)

| Role | Sign in at | Email | Password |
|---|---|---|---|
| Admin | `/admin/login` | admin@nuvora.example | Nuvora-Admin-2026 |
| Manager | `/manager/login` | manager@nuvora.example | Nuvora-Manager-2026 |

Guests have no accounts. They enter their details when they book, then follow the booking with its reference and their email at `/track`.

Promo codes: `WINTER20`, `WELCOME40`.

These accounts exist only after `npm run seed`. Their passwords are public, so never seed the live database. If demo data ever reaches it, create your own administrator with `npm run create-admin`, then run `node scripts/py.mjs backend/manage.py purge-demo`.

## Put it online (Neon and Render)

1. In [Neon](https://console.neon.tech), create a project in the Frankfurt region and copy its connection string.
2. Open https://render.com/deploy?repo=https://github.com/meryam7/NUVORA and sign in. Render reads `render.yaml`.
3. Fill in the three values it asks for, then deploy:
   - `DATABASE_URL`: the Neon connection string
   - `ADMIN_EMAIL`: the email you will sign in with
   - `ADMIN_PASSWORD`: at least 12 characters
4. When the deploy finishes, sign in at `/admin/login` on your new address and change the password.

The first start creates the tables, the hotel catalogue and your administrator. It adds no demo accounts, bookings or money. Later starts only apply new migrations. Managers are invited from **Users** in the admin area.

Then replace the placeholder hotel phone, email, prices, taxes, photos and cancellation policy in the admin area.

Good to know:

- On Render's free plan the site sleeps after 15 minutes without visitors, and the next visit takes about a minute to load. A paid plan removes this.
- Uploads, including medical documents, are stored in the database because the free plan has no permanent disk. They count towards the Neon storage limit.
- Run a single instance: sign-in limits are held in memory.
- On your own domain, set `APP_URL` to its address in Render.
- Never put real keys or passwords in this repository. Keep them in Render's environment settings.

## Turn on email

Set these in Render's environment settings, then redeploy:

- **Without a domain (Brevo):** at https://app.brevo.com, add and confirm your address as a sender and create an API key. Set `BREVO_API_KEY`, `EMAIL_FROM` (for example `NUVORA <your.address@example.com>`) and `EMAIL_ENABLED=true`.
- **With your own domain (Resend):** verify it at https://resend.com/domains. Set `RESEND_API_KEY`, `EMAIL_FROM` (an address on that domain) and `EMAIL_ENABLED=true`.

Brevo is used when both keys are set. Settings in the admin area shows whether recent emails were sent or failed.

While email is off, nothing is sent. Guests follow their booking on the website, and each message is recorded in the `email_log` table.

## Payments

No card provider is connected. Staff record money actually received, by cash, card terminal or transfer, and revenue counts only those records. Online card payment needs a merchant account and an integration.

## Tests

With `npm run db` running: `npm test`. Tests use the separate `nuvora_test` database, which they wipe each time.
