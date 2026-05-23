# StudySprint Pro

StudySprint Pro is an Assignment 2 flashcard learning dashboard. It extends the Assignment 1 flashcard app into a modern React single-page application with user authentication, role-based admin tools, live search, learning history, and MySQL-backed CRUD workflows.

## Problem Description

Students often need a lightweight place to build revision questions, search them quickly, review answers, and track what they have already mastered. StudySprint Pro solves this by combining a flashcard workspace with a focused study mode and an admin view for account and learning-history oversight.

## Technical Stack

- Frontend library: React 18 via UMD scripts in the single SPA page
- Frontend foundation: HTML, CSS, JavaScript
- Backend: Python Flask
- Authentication: Password hashing with Werkzeug and HMAC-signed JWT sessions implemented with Python standard library modules
- Database: MySQL
- Routing: Flask serves one `static/index.html` page plus REST-style JSON API endpoints
- Data entities: `users`, `flashcards`, and `view_history`

## Main Features

- Single-page React interface with dynamic rendering and no page reloads for app workflows
- Registration and login using password hashing and JWT
- Role-based access control for student and admin users
- Flashcard CRUD: create, read, update, delete
- User CRUD: register users, admin view/update/delete users
- Learning history CRUD: create history from viewing/revealing cards, read history, admin update/delete history rows
- Live search for flashcards by question, answer, or category
- Category and mastered-status filters
- Click-to-reveal flashcards and focused study mode
- Admin dashboard showing all users and all learning history
- Responsive layout, loading states, empty states, and user-facing error messages

## Demo Accounts

- Admin: `admin@studysprint.local` / `admin12345`
- Student: `student@studysprint.local` / `student12345`

## Folder Structure

- `app.py`: Flask app, JWT auth helpers, API routes, RBAC checks, and CRUD endpoints
- `config.py`: Loads `.env` and exposes database/JWT settings
- `database.py`: MySQL helpers, schema setup, seed data, and response formatting
- `setup_database.py`: Creates the database/tables and inserts demo data
- `static/index.html`: The single HTML entry point for the React SPA
- `static/app.js`: React components, state management, API calls, live search, and UI workflows
- `static/styles.css`: Responsive dashboard styling
- `db/schema.sql`: MySQL schema export
- `db/seed_flashcards.sql`: SQL seed data export
- `db/flashcards_sample.json`: JSON sample export
- `WORKLOAD.md`: Individual workload allocation statement
- `requirements.txt`: Python dependencies

## How to Run

1. Create `.env` from `.env.example` and update the MySQL password.
2. Install dependencies:

```powershell
pip install -r requirements.txt
```

3. Create and seed the database:

```powershell
python setup_database.py
```

4. Start Flask. Port `5050` is recommended because port `5000` may already be used on some machines:

```powershell
python -m flask --app app run --host 127.0.0.1 --port 5050 --no-debugger --no-reload
```

5. Open `http://127.0.0.1:5050`.

## Assignment 2 Coverage

- Modern frontend library: React
- Backend and database: Flask with MySQL
- Single-page application: one main HTML page with dynamic React rendering
- At least three entities: `users`, `flashcards`, `view_history`
- CRUD on database-backed data: supported through API endpoints and UI workflows
- Security: password hashing, JWT authentication, and role-based admin access
- Submission support: database export files, README, and workload allocation are included

## Challenges Overcome

The main challenge was upgrading the original plain JavaScript flashcard app into a React-based single-page application without losing the smooth study workflow. Another challenge was adding authentication while keeping the interface easy to demonstrate, so the app includes seeded admin and student accounts. The database design also had to grow from one table into three connected entities while preserving existing flashcards from Assignment 1. Finally, the admin tools needed to prove role-based functionality without making the user flow feel cluttered, so user management and learning history are grouped into clear dashboard sections.
