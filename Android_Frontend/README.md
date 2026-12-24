# PhotoBomb Android App: Windows Setup Guide

How to build the Android app on a new Windows laptop and run it on your phone. Run all commands in **PowerShell**.

- **New laptop?** Do Steps 1 to 8 once.
- **Already set up?** Go to [Daily start](#daily-start).

**Set up the backend first.** The app can't log in or load photos without it. Follow the [backend guide](../Python_Backend/README.md) up to Step 8. Its Step 9 (connecting the app) is covered in more detail here.

You need:

| What | Version |
|---|---|
| Android phone | Android 8.0 or newer |
| Android Studio | A recent version that supports Android Gradle Plugin 8.13 |
| JDK | 17 |
| Android SDK Platform | 36 |

You don't need to install Gradle. The project downloads the right version (8.13) by itself.

---

## First-time setup

### Step 1: Install the programs

```powershell
winget install --id Google.AndroidStudio -e
winget install --id Microsoft.OpenJDK.17 -e
```

Open Android Studio once and finish its setup wizard with the **Standard** option. This installs the Android SDK.

Then open **More Actions > SDK Manager** and check that these are installed:

- **SDK Platforms** tab: Android API 36
- **SDK Tools** tab: Android SDK Build-Tools and Android SDK Platform-Tools

### Step 2: Open the project

If you followed the backend guide, the code is already in `$HOME\PhotoBomb`. If not:

```powershell
cd $HOME
git clone https://github.com/Atharv-A2/PhotoBomb.git
```

In Android Studio, choose **Open** and select the **`Android_Frontend`** folder, not the main `PhotoBomb` folder.

Android Studio creates `local.properties` with your SDK location. It is different on every laptop, so don't commit it.

### Step 3: Select JDK 17 and sync

1. Go to **File > Settings > Build, Execution, Deployment > Build Tools > Gradle**.
2. Set **Gradle JDK** to version 17.
3. Click **File > Sync Project with Gradle Files**.

The first sync needs internet and can take several minutes.

> If Android Studio offers to upgrade the Android Gradle Plugin, you can decline. The versions in the project already work together.

### Step 4: Set the backend address

Find the laptop's IP address. Look for "IPv4 Address" under your Wi-Fi adapter:

```powershell
ipconfig
```

Put it in **both** files below, inside `app\src\main`. The examples use `192.168.1.50`.

**1. `java\com\example\photobomb\app\core\constants\ApiConstants.kt`**

```kotlin
const val BASE_URL =
    "http://192.168.1.50:8000/"
```

Keep `http://`, the port and the `/` at the end.

**2. `res\xml\network_security_config.xml`** (create this file if it's missing)

```xml
<?xml version="1.0" encoding="utf-8"?>
<network-security-config>

    <domain-config cleartextTrafficPermitted="true">
        <domain includeSubdomains="true">192.168.1.50</domain>
    </domain-config>

</network-security-config>
```

Here, use only the IP, without `http://` or the port. Android blocks plain `http` connections to any address not in this list.

### Step 5: Check that the phone can reach the backend

1. Start the backend using its [Daily start](../Python_Backend/README.md#daily-start) section.
2. Connect the phone to the same Wi-Fi as the laptop.
3. Open `http://YOUR_IP:8000/health/live` in the phone's browser.

You should see `{"status":"ok"}`. If not, fix this first, because the app won't connect either. Check the firewall rule in Step 9 of the backend guide, or use [ADB instead of Wi-Fi](#use-adb-instead-of-wi-fi).

### Step 6: Connect the phone

Turn on Developer options: go to **Settings > About phone** and tap **Build number** 7 times. The exact menu differs between phones.

Then choose one:

- **USB:** turn on **USB debugging** in Developer options, plug in the phone, and accept the prompt on its screen.
- **Wi-Fi (Android 11 or newer):** turn on **Wireless debugging** in Developer options. In Android Studio, open the device list, choose **Pair Devices Using Wi-Fi**, and scan the QR code from the phone's Wireless debugging screen.

Check the connection:

```powershell
& "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe" devices
```

Your phone should be listed as `device`, not `offline` or `unauthorized`.

### Step 7: Install and run the app

In Android Studio, select your phone at the top and press **Run**.

### Step 8: Create an account and log in

The app is for a single user and has no sign-up screen, so create the account from the laptop. Skip
this if you restored your old database, and use your old login.

1. Open <http://localhost:8000/docs>.
2. Open `POST /api/v1/auth/register` and click **Try it out**.
3. Enter your email and a password, then click **Execute**. You should get a `201` response.
4. Log in to the app with the same details.
5. Upload a photo and check that it appears in the gallery.

---

## Daily start

1. Start the backend using its [Daily start](../Python_Backend/README.md#daily-start) section.
2. Connect the phone to the same Wi-Fi as the laptop.
3. Open PhotoBomb on the phone.

You don't need Android Studio or a cable unless you change the code or the IP.

**If the laptop's IP changed,** repeat Step 4 and press **Run** again. The address is built into the app, so editing the files alone does nothing. Reserving a fixed IP for the laptop in your router settings avoids this.

---

## Forgot your password?

1. On the login page, tap **Forgot password?** and enter your email.
2. Open **Saved Messages** in Telegram, on the account the backend uses, and copy the 6-digit code.
   You may not get a notification for it.
3. Enter the code and a new password.

This logs out every device. The backend, Redis and the laptop's internet connection must be working.

---

## Build from the command line

Open the project in Android Studio at least once first, so that `local.properties` exists. Then set `JAVA_HOME` to your JDK 17 folder and build:

```powershell
cd $HOME\PhotoBomb\Android_Frontend
$env:JAVA_HOME = (Get-Item "C:\Program Files\Microsoft\jdk-17*")[0].FullName
.\gradlew.bat installDebug
```

This builds the app and installs it on the connected phone. To only create the APK, use `assembleDebug`. The file is saved at `app\build\outputs\apk\debug\app-debug.apk`.

---

## Use ADB instead of Wi-Fi

Use this if the network blocks the phone from reaching the laptop, which is common on office or guest Wi-Fi. It sends the app's traffic through the debugging connection, so the laptop's IP and firewall don't matter. USB is the most reliable option.

1. In Step 4, use `127.0.0.1` as the IP in both files.
2. Connect the phone and run:

   ```powershell
   & "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe" reverse tcp:8000 tcp:8000
   ```

3. Press **Run** in Android Studio.

Run the `adb reverse` command again each time the phone reconnects. The app only works while the phone is connected through ADB.

---

## Common problems

| What you see | Fix |
|---|---|
| `SDK location not found` | Open the project in Android Studio so it creates `local.properties`. |
| `Unsupported class file major version` | Gradle is using the wrong Java version. Select JDK 17 as in Step 3. |
| `resource xml/network_security_config not found` | Create the file as shown in Step 4. |
| `Could not resolve com.github.chrisbanes:PhotoView` | Check your internet connection and that <https://jitpack.io> isn't blocked. |
| `CLEARTEXT communication ... not permitted` | The IP in `network_security_config.xml` doesn't match `BASE_URL`. Fix it and run the app again. |
| `Failed to connect` or a timeout | Check that the backend is running and the IP is correct, then repeat Step 5. |
| `Login failed` | The email or password is wrong, or the account doesn't exist in this database. See Step 8. |
| App skips login but the gallery doesn't load | It may have a login from an old database. Clear the app's storage in the phone's settings and log in again. |
| `INSTALL_FAILED_UPDATE_INCOMPATIBLE` | The installed app was built on another laptop. Uninstall it from the phone and press **Run** again. |
| Phone is `offline` or `unauthorized` | Turn debugging off and on, reconnect, and accept the prompt on the phone. |
| Upload finishes but the photo never appears | This is a backend problem. Check the Celery window. |

To see detailed errors from the app, open **Logcat** in Android Studio and filter by `package:mine`.
