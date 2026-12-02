# Deploying RecruitTrack (first skeleton)

Browser → **Vercel** (React) → **Render** (FastAPI) → **Azure MySQL** + **MongoDB Atlas**; voice → **Groq**.

> **Optional, not planned** (decided 1 Dec 2026): the demo runs locally. This guide is kept for later.

Written 1 Dec 2026. Nothing here has been deployed yet. Free offers and menu names change: re-check each linked
page first. Commands are PowerShell, run from the project root.

## 0. Know before you start

- **Written before the merge (not updated):** the merged app uses Person 1's token login; `DEBUG_AUTH` and the
  header login no longer exist, and the database setup is `sql/schema.sql` + `sql/seed_merged.sql`, not `dev_stubs.sql`.
- **What works in this skeleton:** Home, Student experiences, and the assessment API. **Nobody can submit or
  moderate** until Person 1's real login exists, because `DEBUG_AUTH` must stay off. That is intended.
- **Never set `DEBUG_AUTH` on Render.** The code also refuses the debug login there (it checks Render's own `RENDER`
  variable), and the "Dev login" dropdown is not built into the Vercel site.
- The deployed database starts with the **made-up seed** from `sql/dev_stubs.sql` (Example Tech, ...) and no
  experiences. Your local rows are not copied.
- The FastAPI docs page (`/docs`) is public too.
- **Costs:** set a budget alert on Azure. Going over the free amounts is billed or uses up student credit.

### Memory (measured 1 Dec 2026)

Ubuntu 24.04 (WSL), Python 3.12, only `requirements-prod.txt`, `STT_BACKEND=groq`, `MALLOC_ARENA_MAX=2`, with
512 MB **enforced** and no swap. Databases were unreachable and Groq was a local fake.

| Moment | Memory in use | Highest so far |
|---|---|---|
| After startup | 82 MB | 82 MB |
| After the first tagger call (spaCy loaded) | 191 MB | 191 MB |
| After ten 10,000-character submissions at once | 197 MB | 227 MB |
| After five 2 MB recordings at once (3 get 503 "busy") | 199 MB | 227 MB |
| After four 25 MB recordings at once (2 get 503) | 305 MB | 305 MB |
| After 150 MB uploads without login (413) | 305 MB | 305 MB |

It fits. On Windows with the real databases connected: 103 MB after startup, 186 MB with spaCy (Windows counts
memory differently). Before `body_limit.py` and the spaCy lock, ten long submissions peaked at 577 MB and the
limited run was killed. Not measured: Render itself, long uptime, or real traffic.

Render free also has only about 0.1 CPU, so the first request after a sleep (about a minute) and the first spaCy
call will be slow. Open the site a few minutes before a demo.

## 1. Git repository

Agree with Person 1 first. Render and Vercel deploy from a Git host. Use a **private** repository: it contains the
mid-term report. Check `git status` and `git log --stat` for `.env` (it must never appear) before the first push.

## 2. Azure Database for MySQL (Flexible Server)

1. Portal → *Azure Database for MySQL flexible servers* → Create. Burstable **B1ms**, MySQL **8.0.16 or newer**
   (older versions ignore our CHECK constraints), 32 GB, no high availability. Pick a region near Render's Singapore
   that your student subscription allows; some student accounts can't create it in every region.
2. Networking: *Public access*. Add **your own IP** now; Render's addresses come in step 5.
   Do not use "allow 0.0.0.0–255.255.255.255".
3. *Server parameters*: check `log_bin_trust_function_creators` = **ON** (Azure documents ON as the default). If it is
   OFF, our trigger fails with error 1419. Keep `require_secure_transport` = ON (encrypted connections only).
4. Load our SQL, **in this order** (each command asks for the admin password; all three can be run again safely):

```powershell
$mysql  = "C:\Program Files\MySQL\MySQL Server 9.0\bin\mysql.exe"
$server = "YOURSERVER.mysql.database.azure.com"
$admin  = "YOURADMIN"
& $mysql -h $server -u $admin -p --ssl-mode=REQUIRED -e "CREATE DATABASE recruittrack CHARACTER SET utf8mb4"
& $mysql -h $server -u $admin -p --ssl-mode=REQUIRED recruittrack -e "source sql/dev_stubs.sql"
& $mysql -h $server -u $admin -p --ssl-mode=REQUIRED recruittrack -e "source sql/person2_tables.sql"
& $mysql -h $server -u $admin -p --ssl-mode=REQUIRED recruittrack -e "source sql/person2_programs.sql"
```

   Do **not** run `migrate_*.sql` (only for old databases), `demo_*.sql` or `docs/*.sql`.
   When Person 1's `schema.sql` exists, it replaces `dev_stubs.sql`.
5. Check: 10 tables, 1 view, 1 trigger, 1 procedure:

```powershell
& $mysql -h $server -u $admin -p --ssl-mode=REQUIRED recruittrack -e "SHOW FULL TABLES; SHOW TRIGGERS; CALL sp_fallback_companies();"
```

6. Give the app its own user that can't change the schema (not rehearsed). Choose a long password:

```sql
CREATE USER 'rt_app'@'%' IDENTIFIED BY 'LONG-PASSWORD' REQUIRE SSL;
GRANT SELECT, INSERT, UPDATE, DELETE, EXECUTE ON recruittrack.* TO 'rt_app'@'%';
```

`MYSQL_URL` = `mysql+pymysql://rt_app:LONG-PASSWORD@YOURSERVER.mysql.database.azure.com:3306/recruittrack`
Special characters in the password (`@ : / ? # %`) must be URL-encoded; letters and digits only avoids that.
`MYSQL_TLS=1` makes the app encrypt **and** check the server's certificate (both Azure root certificates are in
`certifi`).

Rehearsed on MySQL 9.0.1 with a user without SUPER: steps 4 and 5 gave exactly this, and with the parameter OFF
`person2_programs.sql` failed with 1419.

## 3. MongoDB Atlas

1. Create a **Free** cluster (0.5 GB) near Singapore.
2. *Database Access* → add a user (password login) with **specific privileges** on database `recruittrack`:
   **readWrite** and **dbAdmin**. `dbAdmin` is needed because `ensure_indexes()` runs `collMod` to install the
   `$jsonSchema` validator. With readWrite alone the app still starts, but logs
   `Could not create MongoDB indexes` and runs **without** the validator and possibly without the unique index.
3. *Network Access*: add your own IP now, Render's in step 5.
4. *Connect → Drivers → Python* gives `MONGO_URI` = `mongodb+srv://USER:PASSWORD@CLUSTER.mongodb.net/` (URL-encode
   the password).

## 4. Groq (speech-to-text)

1. console.groq.com → create an API key → `GROQ_API_KEY`. Our Groq code has **never been called for real**: test one
   recording once login exists. Re-check the model name and limits (docs: 25 MB per file on the free tier).
2. *Settings → Data Controls*: turn on **Zero Data Retention**. By default Groq doesn't keep requests, but may log
   inputs for up to 30 days for troubleshooting or abuse checks, and keeps such data in the United States.

## 5. Render (backend)

1. New → **Blueprint** → the repository. Render reads `render.yaml` and asks for the `sync: false` values below.
2. After creation: *Connect → Outbound* lists Render's IP ranges for the region. Add them to the **Azure firewall**
   (as start–end ranges) and **Atlas Network Access**. They are shared with other Render customers, so passwords
   and TLS still matter.
3. Check `https://YOURAPI.onrender.com/api/health` → `{"mysql":"ok","mongodb":"ok"}`, and that the log has no
   "Could not create MongoDB indexes". MySQL down → usually firewall, password or `MYSQL_TLS`.

| Variable | Value on Render | Where from |
|---|---|---|
| `PYTHON_VERSION` | `3.12.4` | `render.yaml` (Render's own default is newer and untested with us) |
| `WEB_CONCURRENCY` | `1` | `render.yaml` |
| `MALLOC_ARENA_MAX` | `2` | `render.yaml` |
| `MYSQL_URL` | `mysql+pymysql://...` | **secret**, step 2 |
| `MYSQL_TLS` | `1` | `render.yaml` |
| `MONGO_URI` | `mongodb+srv://...` | **secret**, step 3 |
| `MONGO_DB` | `recruittrack` | `render.yaml` |
| `CORS_ORIGINS` | `https://YOURSITE.vercel.app` | asked for; step 6 |
| `STT_BACKEND` | `groq` | `render.yaml` |
| `GROQ_API_KEY` | `gsk_...` | **secret**, step 4 |
| `GROQ_STT_MODEL` | `whisper-large-v3` | `render.yaml` |
| `DEBUG_AUTH` | **must not exist** | – |
| `WHISPER_MODEL` | not needed | only for `STT_BACKEND=local` |
| `PORT` | set by Render | – |

## 6. Vercel (frontend)

1. Add New Project → the repository → **Root Directory: `frontend`**, framework **Vite**. `frontend/vercel.json` must
   be inside that folder: it sends `/submit`, `/experiences`, `/admin/queue` to the React app.
2. Environment variable, for Production (and Preview if you use it):

| Variable | Value |
|---|---|
| `VITE_API_URL` | `https://YOURAPI.onrender.com` (https, no path) |

   It is built into the public JavaScript, so never put a secret in a `VITE_` variable. Changing it needs a redeploy.
   If it is missing or wrong, the build stops with a message.
3. Put the site's address in Render's `CORS_ORIGINS` (several addresses: comma-separated). Preview deployments have
   other addresses and are refused unless added.

## 7. Check the deployed site

1. Home shows "connected (MySQL ok, MongoDB ok)".
2. Open `/experiences` directly and press F5: no 404.
3. `/admin/queue`: "Not allowed".
4. These must print **401** (proves the debug login is off) and **200**:

```powershell
$api = "https://YOURAPI.onrender.com"
try { (Invoke-WebRequest "$api/api/experiences/pending" -Headers @{ "X-Debug-Role" = "admin"; "X-Debug-User" = "1" } -UseBasicParsing).StatusCode } catch { $_.Exception.Response.StatusCode.value__ }
(Invoke-WebRequest "$api/api/experiences" -UseBasicParsing).StatusCode
```

## If something fails

| Symptom | Likely cause |
|---|---|
| "Cannot reach the server" on the site | Render still waking up, or `CORS_ORIGINS` doesn't match the site's address |
| 503 "The database is not available" | Azure server stopped, firewall, or wrong password |
| Error 1419 when loading SQL | `log_bin_trust_function_creators` is OFF |
| `CERTIFICATE_VERIFY_FAILED` | Wrong host name in `MYSQL_URL` (use the full `*.mysql.database.azure.com` name) |
| Vercel build: "VITE_API_URL must be..." | Step 6.2 |
| 404 on `/submit` after F5 | Root Directory isn't `frontend` |
| Render: "Ran out of memory" | More than one worker, or `requirements.txt` installed instead of `requirements-prod.txt` |
| 413 / 503 "Other recordings..." | Working as intended (`backend/services/body_limit.py`) |

## Sources (checked 1 Dec 2026)

- Render: [free plan](https://render.com/docs/free), [Blueprint reference](https://render.com/docs/blueprint-spec),
  [Python version](https://render.com/docs/python-version),
  [outbound IPs](https://render.com/changelog/adopting-new-outbound-ip-ranges-for-all-regions)
- Azure: [students offer](https://azure.microsoft.com/en-us/free/students),
  [server parameters](https://learn.microsoft.com/en-us/azure/mysql/flexible-server/concepts-server-parameters),
  [error 1419](https://learn.microsoft.com/en-us/azure/mysql/flexible-server/how-to-troubleshoot-common-errors),
  [TLS](https://learn.microsoft.com/en-us/azure/mysql/security/security-tls)
- MongoDB: [collMod needs dbAdmin](https://www.mongodb.com/docs/manual/reference/command/collmod/),
  [free cluster limits](https://www.mongodb.com/docs/atlas/reference/free-shared-limitations/),
  [IP access list](https://www.mongodb.com/docs/atlas/security/ip-access-list/)
- Vercel: [Vite](https://vercel.com/docs/frameworks/frontend/vite)
- Groq: [speech to text](https://console.groq.com/docs/speech-to-text), [your data](https://console.groq.com/docs/your-data)
