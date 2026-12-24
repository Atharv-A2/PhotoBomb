# PhotoBomb Backend: Windows Setup Guide

How to get the backend running on a new Windows laptop. Run all commands in **PowerShell**.

- **New laptop?** Do Steps 1 to 9 once.
- **Already set up?** Go to [Daily start](#daily-start).

Four things must be running for the app to work:

| Program | What it does | Port |
|---|---|---|
| PostgreSQL | Stores users and media records | 5432 |
| Redis | Passes jobs from the API to Celery | 6379 |
| FastAPI | The API the Android app talks to | 8000 |
| Celery | Reads metadata, makes thumbnails, uploads to Telegram | none |

---

## Before you leave the old laptop

Git does not contain everything. Save these somewhere private:

1. **The `.env` file** in `Python_Backend`. It holds your passwords and Telegram login. Never commit or share it.
2. **The database and thumbnails**, if you want to keep your existing gallery. See [Move your old data](#move-your-old-data).

---

## First-time setup

### Step 1: Install the programs

```powershell
winget install --id Git.Git -e
winget install --id Python.Python.3.13 -e
winget install --id OliverBetz.ExifTool -e
winget install --id Gyan.FFmpeg -e
winget install --id PostgreSQL.PostgreSQL.17 -e --interactive
```

In the PostgreSQL installer:

- Choose a password for the `postgres` user and **remember it**. Use only letters and numbers, because symbols can break the database URL.
- Keep the port as `5432`.
- You can skip Stack Builder at the end.

### Step 2: Install Redis

This downloads Redis and extracts it to `C:\Tools\Redis`:

```powershell
New-Item -ItemType Directory -Force C:\Tools\Redis
Invoke-WebRequest "https://github.com/taizod1024/redis-windows-fork/releases/download/8.12.2/Redis-8.12.2-Windows-x64-msys2.zip" -OutFile "$env:TEMP\redis.zip" -UseBasicParsing
Expand-Archive "$env:TEMP\redis.zip" C:\Tools\Redis -Force
```

### Step 3: Check the installs

**Close PowerShell and open a new one**, otherwise it won't find the new programs.

```powershell
git --version
py -3.13 --version
exiftool -ver
ffmpeg -version
ffprobe -version
& "C:\Program Files\PostgreSQL\17\bin\psql.exe" --version
C:\Tools\Redis\redis-server.exe --version
```

Each command should print a version. Fix any that fail before continuing.

### Step 4: Download the code

```powershell
cd $HOME
git clone https://github.com/Atharv-A2/PhotoBomb.git
cd PhotoBomb\Python_Backend
```

Run every remaining command from this `Python_Backend` folder.

### Step 5: Install the Python packages

```powershell
py -3.13 -m venv .venv
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.lock.txt
```

You should now see `(.venv)` at the start of the prompt.

> Use `requirements.lock.txt`, not `requirements.txt`. The second one is missing Telethon, which the Telegram code needs.

### Step 6: Create the `.env` file

**If you saved your old `.env`:** copy it into `Python_Backend`, change the password in `DATABASE_URL` to the one from Step 1, and go to Step 7.

**If you don't have it:** run `notepad .env`, click Yes to create the file, and paste this:

```ini
APP_NAME=PhotoBomb
APP_ENV=development
DEBUG=true
API_V1_PREFIX=/api/v1

DATABASE_URL=postgresql+asyncpg://postgres:YOUR_POSTGRES_PASSWORD@localhost:5432/photobomb
REDIS_URL=redis://localhost:6379

JWT_SECRET=PASTE_RANDOM_VALUE_1
JWT_REFRESH_SECRET=PASTE_RANDOM_VALUE_2

TELEGRAM_API_ID=YOUR_API_ID
TELEGRAM_API_HASH=YOUR_API_HASH
TELEGRAM_MEDIA_CHAT_ID=YOUR_CHAT_ID
TELEGRAM_STRING_SESSION=

LOG_LEVEL=INFO
ACCESS_TOKEN_EXPIRE_MINUTES=15
REFRESH_TOKEN_EXPIRE_DAYS=30

FFMPEG_BINARY=ffmpeg
FFPROBE_BINARY=ffprobe
EXIFTOOL_BINARY=exiftool
```

Then fill in the values:

- **JWT secrets:** run this twice and paste a different result into each one.

  ```powershell
  python -c "import secrets; print(secrets.token_hex(32))"
  ```

- **`TELEGRAM_API_ID` and `TELEGRAM_API_HASH`:** log in at <https://my.telegram.org> and open "API development tools".
- **`TELEGRAM_MEDIA_CHAT_ID`:** the numeric ID of the Telegram chat that stores your media. It is a negative number for groups and channels. Use the same chat as before if you want your old media to keep working.
- **`TELEGRAM_STRING_SESSION`:** save `.env` with the values above, then run the command below. Enter your phone number with country code and the login code Telegram sends you. Paste the long text it prints into `.env`.

  ```powershell
  python app\scripts\generate_string_session.py
  ```

> The string session gives full access to your Telegram account. Treat it like a password.

### Step 7: Create the database

Enter your PostgreSQL password when asked:

```powershell
& "C:\Program Files\PostgreSQL\17\bin\psql.exe" -h localhost -U postgres -c "CREATE DATABASE photobomb;"
```

**Bringing data from the old laptop?** Do [Move your old data](#move-your-old-data) now, then go to Step 8.

**Starting fresh?** Create the tables and the Telegram storage entry:

```powershell
python -m alembic upgrade head
python app\scripts\seed_storage_providers.py
```

The last command should print `Telegram provider created`. Don't skip it, or uploads fail with "Telegram provider not configured".

### Step 8: Start everything

Follow [Daily start](#daily-start) below, then come back for Step 9.

### Step 9: Connect the Android app

1. Find the laptop's IP address. Look for "IPv4 Address" under your Wi-Fi adapter:

   ```powershell
   ipconfig
   ```

2. Put that IP in these two files inside `Android_Frontend\app\src\main`:
   - `java\com\example\photobomb\app\core\constants\ApiConstants.kt`: change `BASE_URL`, for example `"http://192.168.1.50:8000/"`. Keep the `/` at the end.
   - `res\xml\network_security_config.xml`: add the same IP as a `<domain>`.

3. Allow port 8000 through the firewall. Run this once in PowerShell **as Administrator**:

   ```powershell
   New-NetFirewallRule -DisplayName "PhotoBomb API" -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private
   ```

   This only applies if Windows has your Wi-Fi set as a **Private** network.

4. Connect the phone to the same Wi-Fi and open `http://YOUR_IP:8000/health/live` in its browser. You should see `{"status":"ok"}`.
5. Rebuild and run the Android app.

The IP can change when you switch networks. If the app stops connecting, repeat steps 1, 2 and 5.

---

## Daily start

PostgreSQL starts with Windows if you used the installer in Step 1. Open **three** PowerShell windows for the rest and keep them open.

**Window 1: Redis**

```powershell
C:\Tools\Redis\redis-server.exe
```

**Window 2: API**

```powershell
cd $HOME\PhotoBomb\Python_Backend
.\.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

**Window 3: Celery**

```powershell
cd $HOME\PhotoBomb\Python_Backend
.\.venv\Scripts\Activate.ps1
python -m celery -A app.workers.celery.app:celery_app worker --pool=threads --concurrency=3 -l info
```

Keep `--pool=threads`, because Celery's default mode does not work properly on Windows. `--concurrency=3` processes three files at once. Going much higher can hit Telegram's rate limits.

### Check that it works

1. Window 2 shows `Application startup complete`.
2. Window 3 shows `celery@... ready`.
3. <http://localhost:8000/docs> opens in the browser.
4. Upload a photo from the app. Window 3 should show the task finish without a red error.

Always check the Celery window. The API can return `200 OK` for an upload even when processing fails afterwards.

**To stop:** press `Ctrl+C` in each window.

---

## Move your old data

Your photos and videos are in Telegram, but the database is what links them to the app. You need both the database and the thumbnails.

**On the old laptop**, from the `Python_Backend` folder:

```powershell
pg_dump -h localhost -U postgres -Fc -f photobomb.dump photobomb
Compress-Archive storage\thumbnails thumbnails.zip
```

If `pg_dump` is not found, use its full path, for example `& "C:\Program Files\PostgreSQL\17\bin\pg_dump.exe"`.

Copy `photobomb.dump`, `thumbnails.zip` and `.env` to the new laptop. Keep the dump private and don't commit it.

**On the new laptop**, put both files in `Python_Backend`, finish the `CREATE DATABASE` command in Step 7, then run:

```powershell
& "C:\Program Files\PostgreSQL\17\bin\pg_restore.exe" -h localhost -U postgres -d photobomb photobomb.dump
New-Item -ItemType Directory -Force storage
Expand-Archive thumbnails.zip storage -Force
python -m alembic upgrade head
python app\scripts\seed_storage_providers.py
```

**Fix the thumbnail paths.** The database stores full paths, so old thumbnails break if the project folder has moved. See what the old path looks like:

```powershell
& "C:\Program Files\PostgreSQL\17\bin\psql.exe" -h localhost -U postgres -d photobomb -c "SELECT path FROM media_thumbnail LIMIT 1;"
```

Then replace the part before `\storage`. Change both example paths to your own:

```powershell
& "C:\Program Files\PostgreSQL\17\bin\psql.exe" -h localhost -U postgres -d photobomb -c "UPDATE media_thumbnail SET path = replace(path, 'C:\OLD\PhotoBomb\Python_Backend', 'C:\NEW\PhotoBomb\Python_Backend');"
```

---

## Common problems

| What you see | Fix |
|---|---|
| `[WinError 2]` or `Failed to read metadata` in Celery | ExifTool or FFmpeg is missing. Check `exiftool -ver` and `ffmpeg -version`, then restart Celery in a **new** window. |
| `Activate.ps1 cannot be loaded` | Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`. |
| `No module named ...` | The virtual environment is not active. Run `.\.venv\Scripts\Activate.ps1`. |
| `database_url Field required` | `.env` is missing, or you are not in the `Python_Backend` folder. Check it isn't named `.env.txt`. |
| `password authentication failed` | The password in `DATABASE_URL` is wrong. |
| Connection refused on port `5432` | Start PostgreSQL from the Windows **Services** app. |
| Connection refused on port `6379` | Redis is not running. Start Window 1. |
| `TELEGRAM_STRING_SESSION is not configured` | Generate it as shown in Step 6. |
| `Telegram provider not configured` | Run `python app\scripts\seed_storage_providers.py`. |
| Upload works but the photo never appears | Celery is not running or has an error. Check Window 3. |
| Phone can't connect | Check the Wi-Fi, IP address and firewall in Step 9. |
| Password reset says it couldn't send the code | Check the laptop's internet connection and the Telegram errors in Window 2. |
| Password reset code doesn't arrive | Check **Saved Messages** in the Telegram account the backend uses, and that the email matches your PhotoBomb login. |

After changing `.env`, restart both the API and Celery.
