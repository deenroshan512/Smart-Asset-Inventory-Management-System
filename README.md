# Smart Asset & Inventory Management System (SAIMS)

A Django app where a company tracks its assets (laptops, monitors, furniture, tools), its consumable stock (cables, toner, paper), which employee holds which asset, and repair tickets.

**Module 1 status:** backend, all models, admin panel, dummy data, and a small HTML layer (login, a dashboard with counts and charts, raise-ticket form).

**Dashboard charts** are plain HTML/CSS bars, with no chart library. Hovering or tabbing to a bar shows its value and share of the total.
- Admin: assets by status, assets by type, repair tickets by status, assets purchased per year.
- Technician: my open tickets by priority.
- Employee: my tickets by status (shown once they have raised a ticket).

## Quick start

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows  (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env            # then set DJANGO_SECRET_KEY
python manage.py migrate
python manage.py seed_data        # dummy data (add --flush to reset)
python manage.py runserver
```

- App: http://127.0.0.1:8000/
- Admin: http://127.0.0.1:8000/admin/

Seeded logins (one password per role):

| Username | Role | Password |
|---|---|---|
| `admin` | Admin (superuser) | `Admin@2026` |
| `tech.ravi`, `tech.meera` | Technician | `Tech@2026` |
| `john.doe`, `priya.s`, `arjun.n`, … | Employee | `Employee@2026` |

To reset seeded users to these passwords, run `python manage.py seed_data --assets 0 --reset-passwords`.

Run the tests with `python manage.py test apps`.

## Project layout

```
config/            settings (read from env vars), urls, wsgi/asgi
apps/
  core/            TimeStampedModel base, dashboard + ticket form views, seed_data command, tests
  accounts/        Custom User (role: ADMIN / EMPLOYEE / TECHNICIAN, employee_id, department)
  assets/          Asset
  inventory/       InventoryItem + StockTransaction (stock ledger)
  assignments/     Assignment (asset -> employee, assigned/returned dates)
  maintenance/     RepairTicket
templates/         base, login, dashboard, ticket form (Bootstrap via CDN)
```

## Data model

| Model | Key fields |
|---|---|
| **User** | username, role, employee_id, department, phone |
| **Asset** | asset_tag, name, type, serial_number (unique), status, purchase_date, cost, warranty_expiry, location |
| **InventoryItem** | sku, name, item_type, quantity, threshold, unit, unit_cost, supplier |
| **StockTransaction** | item, IN/OUT, quantity, issued_to, performed_by |
| **Assignment** | asset, employee, date_assigned, expected_return_date, date_returned, condition |
| **RepairTicket** | asset, issue, description, status, priority, reported_by, assigned_technician, resolved_at |

## Business rules

- **Asset status is kept in sync automatically.** It is set by signals on Assignment and RepairTicket:
  open ticket → *Under Repair*; otherwise active assignment → *Assigned*; otherwise → *Available*.
  *Retired* and *Lost* are set by hand and are never overwritten by the sync.
- **One holder per asset.** A partial unique constraint in the database stops an asset having two active assignments. Model validation also blocks assigning an asset that is retired, lost or under repair.
- **Return date** cannot be earlier than the assignment date (database check constraint).
- **Inventory quantity changes only through stock transactions.** Each transaction locks the item row and updates it atomically. A Stock Out cannot take quantity below zero, and transactions cannot be edited afterwards.
- **Low stock** means `quantity <= threshold`.
- **Ticket `resolved_at`** is set when a ticket is Resolved or Closed, and cleared if the ticket is reopened.
- **Roles:** Admin users always get `is_staff`, so they can use the admin panel. Employees can only raise tickets for assets they currently hold.

## Admin panel

Every model has list filters, search and ordering. Additions:

- **Assets:** coloured status badges, current holder column, warranty filter, date hierarchy, inline assignment history and tickets. Actions: *Retire*, *Mark lost*, *Recalculate status*.
- **Inventory:** stock-level filter (low / out / ok), threshold editable from the list, read-only transaction history inline.
- **Assignments:** filter for active / returned / overdue; *Mark returned* action.
- **Repair tickets:** actions to bulk-change status and *Assign to me*.

## Environment variables

See `.env.example`. The important ones are `DJANGO_DEBUG`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS` and `DB_ENGINE` (`sqlite` or `postgres` plus the `DB_*` settings). When `DJANGO_DEBUG=False`, the settings also turn on SSL redirect, secure cookies and HSTS, and expect HTTPS from a reverse proxy.
