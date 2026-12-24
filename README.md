# PhotoBomb

PhotoBomb is a personal photo and video gallery for Android that stores your files in Telegram.

You upload photos and videos from your phone to a small server on your own laptop. The server saves the originals in your Telegram chat and keeps what the app needs to show them as a gallery.

## What it does

- **Upload** photos and videos, with progress for each file
- **Browse** everything in one gallery, grouped by date
- **View** photos full screen with zoom
- **Stream** videos without downloading them first
- **Download** originals back to your phone

## How it works

```text
Android app  <-- Wi-Fi -->  Backend on your laptop  <-- Internet -->  Telegram
```

1. The app sends a photo or video to the backend.
2. The backend reads its date and size, and creates a thumbnail.
3. It uploads the original file to your Telegram chat.
4. The photo or video appears in the gallery.

When you open something, the backend gets it from Telegram. It keeps recent files on the laptop, so they open faster next time.

## Where your data is stored

| Data | Location |
|---|---|
| Original photos and videos | Your Telegram chat |
| Accounts, dates and file details | PostgreSQL database on the laptop |
| Thumbnails and recently used files | `Python_Backend\storage` on the laptop |

**Back up the database and thumbnails.** Your originals stay in Telegram, but the app can't find them without the database.

## Project folders

| Folder | What it contains | Built with |
|---|---|---|
| [`Android_Frontend`](Android_Frontend/README.md) | The Android app | Kotlin, Room, WorkManager, ExoPlayer, Coil |
| [`Python_Backend`](Python_Backend/README.md) | The API and background worker | FastAPI, Celery, PostgreSQL, Redis, Telethon |

## Getting started

1. Set up the backend with the [backend guide](Python_Backend/README.md).
2. Build and connect the app with the [Android guide](Android_Frontend/README.md).

You need a Windows laptop, a phone with Android 8.0 or newer, and a Telegram account.

## Good to know

- The laptop must be on, with the backend running, for the app to work.
- The phone and laptop normally need to be on the same Wi-Fi.
- This is a personal project for use on a trusted home network. Don't expose the backend to the internet.
- Never share or commit the backend's `.env` file. It gives access to your Telegram account.
