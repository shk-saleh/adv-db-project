# Job Application Tracking System — Distributed Database Project

Advanced Database Systems project. The project starts with a single-node MongoDB
baseline and will later be extended into a sharded MongoDB cluster with replica sets.

## Phase 1 scope

- Start one standalone MongoDB 7.0 container with Docker Compose.
- Initialize the `job_tracker` database and its collections/indexes.
- Verify connectivity from Python using PyMongo.

The data generator and benchmark implementation will be added in the next steps.
Deliverable 1 requires at least 200,000 documents and benchmarks at 1, 4, 8 and
16 concurrent clients for 60 seconds each.

## Requirements

- Windows 11
- Docker Desktop using Linux containers
- Docker Compose v2 (`docker compose`)
- Python 3.10 or newer
- VS Code (recommended)

## 1. Start MongoDB

Open PowerShell in the repository root:

```powershell
docker compose up -d
docker compose ps
```

Wait until the `mongodb` service reports `healthy`.

To inspect logs:

```powershell
docker compose logs -f mongodb
```

## 2. Verify MongoDB directly

```powershell
docker compose exec mongodb mongosh job_tracker --eval "db.runCommand({ ping: 1 })"
```

List collections:

```powershell
docker compose exec mongodb mongosh job_tracker --eval "db.getCollectionNames()"
```

## 3. Set up Python

Create and activate a virtual environment:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks activation, run this for the current terminal session:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

Install dependencies:

```powershell
py -m pip install --upgrade pip
pip install -r requirements.txt
```

## 4. Check Python connectivity

```powershell
py scripts/check_connection.py
```

Expected output should include:

```text
Connection successful.
Database: job_tracker
Collections: ['applications', 'jobs', 'users']
- users: 0 documents
- jobs: 0 documents
- applications: 0 documents
```

The order of collection names may differ.

## 5. Stop MongoDB

Stop containers but preserve the database volume:

```powershell
docker compose down
```

Start again with the existing data:

```powershell
docker compose up -d
```

## 6. Reset the database completely

WARNING: this deletes the MongoDB data volume and all documents stored in it.

```powershell
docker compose down -v
docker compose up -d
```

The initialization script runs again because MongoDB sees a fresh data directory.

## Database model

### `users`
Stores synthetic job-seeker accounts. The email field has a unique index.

### `jobs`
Stores job listings, company names, titles and creation dates.

### `applications`
The primary collection for the benchmark. Each document represents a user's
application to a job. The initial workload will emphasize lookups by `userId`,
new application inserts and a critical submission operation.

## Important notes

- This development baseline has no authentication. Do not expose port 27017
  to an untrusted network.
- The initialization script runs only on the first startup of an empty data
  volume. Editing `scripts/init.js` does not rerun it against an existing volume.
- Keep the same data set, workload mix, load generator and benchmark duration
  when comparing the single-node baseline with the distributed cluster.
- Do not invent or manually fill benchmark results. Record actual measurements.

## Repository layout

```text
distributed-db-job-tracker/
├── docker-compose.yml
├── README.md
├── requirements.txt
├── .env.example
├── .gitignore
├── scripts/
│   ├── init.js
│   └── check_connection.py
├── generator/
├── benchmark/
└── docs/
```
