# The Android app

The app is the live website inside a [Capacitor 9](https://capacitorjs.com) shell, plus what only an app can do:

- **Google sign-in on the phone** (`@capgo/capacitor-social-login`, Android Credential Manager). Google blocks its web
  button inside apps. The phone asks for an ID token for the same *web* client ID, so `/api/auth/google` is unchanged.
- **Notifications through Firebase Cloud Messaging** (`@capacitor/push-notifications`). `push.notify()` sends to browsers
  (Web Push) and to phones (`backend/app/phone.py`). Water reminders go to the phone instead of email when someone has the app.
- **Steps and workouts from Health Connect** (`@capgo/capacitor-health`), read only, each time the app opens or comes back
  to the screen. The rules against double counting are at the top of `backend/app/health_sync.py`.

- **Invite links open in the app** (`/join/...` and `/invite/...`, Android App Links). The site vouches for the app in
  `frontend/public/.well-known/assetlinks.json`, which holds the SHA-256 of all three Google Play signing keys. A new
  signing key must be added there too. Someone who installs the app after getting a link pastes it on the sign-in page.
- **Barcode scanning** (`barcode.js`, `BarcodeScanner.vue`) and **GPS runs** (`gps.js`, `RunTracker.vue`) are website
  features that only need the app's camera and location permission, asked for on first use. GPS works while the app is
  on the screen; there is no background location.

The app loads the live site (`frontend/capacitor.config.js`), so website changes reach the app without a new release.
A new app release is only needed when native parts change: a plugin, a permission, the icon or the Android version.
If a change needs a plugin the installed app doesn't have yet, check `Capacitor.isPluginAvailable()` first.

Where things are:

| What | Where |
|---|---|
| App helper (sign-in, notifications, Health Connect) | `frontend/src/phone.js` |
| Health Connect card | `frontend/src/components/PhoneHealthCard.vue` |
| Android project | `frontend/android/` (app ID `com.fitnesssquad.app`, can never change) |
| Permissions | `frontend/android/app/src/main/AndroidManifest.xml`: camera, location, and from Health Connect only `READ_STEPS`, `READ_EXERCISE` and `READ_DISTANCE`; the plugin's other health permissions and the advertising ID are removed |
| Offline page | `frontend/app-shell/offline.html` |
| Icons | `python scripts/android-icons.py` makes them from `frontend/public/` |
| Account deletion | `DELETE /api/me`, page `/delete-account` |

## Building (Windows, Git Bash)

Needs Docker (Node 24 runs there) and Android Studio (its Java and the Android SDK).

```bash
ADMIN_EMAILS=you@gmail.com scripts/android-local.sh   # this checkout on http://localhost:8093, own empty database
scripts/android-build.sh test                         # debug APK that opens localhost:8093
adb reverse tcp:8093 tcp:8093 && adb install -r frontend/android/app/build/outputs/apk/debug/app-debug.apk
scripts/android-build.sh debug                        # debug APK that opens the live site
scripts/android-build.sh release                      # signed .aab for Google Play (refuses a test build)
```

`adb` is in `%LOCALAPPDATA%\Android\Sdk\platform-tools`. Phone: Settings > About phone > tap "Build number" 7 times,
then Settings > System > Developer options > USB debugging on.

## Secrets: never in the repo

| What | Where it lives |
|---|---|
| Upload key + its password | `%USERPROFILE%\fitness-squad-keys\` (made by `scripts/android-make-key.ps1`). **Back up this folder.** |
| `google-services.json` | `frontend/android/app/` (git-ignored). Download it again from Firebase if lost. |
| Cloud Run setting `FCM_PROJECT_ID` | the Firebase project ID. Not a secret, but the deploy doesn't set it. |

No Firebase key file is needed. The Firebase project is `abburi-f2ce1`; in it, Cloud Run's own identity
`fitness-run@finhub-510316.iam.gserviceaccount.com` has the role **Firebase Cloud Messaging API Admin**.

## Google sign-in clients (project `finhub-510316`, Google Auth Platform > Clients)

One Android client per signing key, package `com.fitnesssquad.app`. The consent screen and the web client are shared with
other apps: never change them.

- `Fitness Squad Android (debug)`: this computer's debug key, SHA-1 `EF:59:27:F5:6D:AC:A7:58:90:DD:DF:48:49:CA:4E:3C:4F:D6:66:7C`
- `Fitness Squad Android (upload key)`: SHA-1 `30:25:16:5B:21:2E:85:77:BF:E0:B7:D9:5B:8B:1D:16:00:BA:94:57`
- `Fitness Squad Android (Google Play key)`: SHA-1 `9B:4D:6A:19:95:2C:61:0C:EE:56:A2:53:8E:25:E9:09:F2:00:CD:77`
- `Fitness Squad Android (Google Play previous key)`: SHA-1 `69:4F:CD:7D:6B:BF:43:FE:29:C4:68:47:EC:71:12:E7:91:4A:0E:D1`
- `Fitness Squad Android (Google Play post-quantum key)`: SHA-1 `FB:E5:8D:58:F9:19:CE:BC:9F:33:FF:E4:81:0F:1E:D0:D2:7C:1D:2E`

Google Play lists all three of its keys under Protected with Play > App signing. Any of them may sign the app on a phone.

## Google Play: internal testing checklist

1. **Developer account**: play.google.com/console, US$25 once, identity check. A personal account is fine.
   Before going public, a personal account needs a **closed test with at least 12 testers for 14 days**.
2. **Create app**: name Fitness Squad, app, free. Turn on **Play App Signing** (the default).
3. **Upload**: Test and release > Testing > Internal testing > Create release > upload `app-release.aab`.
   Add testers by email list (up to 100). They get a link to opt in, then install from Play.
   Raise `versionCode` in `frontend/android/app/build.gradle` for every upload.
4. **Sign-in client for Play's key**: copy the SHA-1s from Protected with Play > App signing and add an Android client for each (above).
   Without it, Google sign-in fails for anyone who installs from Play.
5. **App content** (Policy and programs > App content):
   - Privacy policy: `https://fitness-410166582326.europe-west1.run.app/privacy`
   - App access: all functions need an invite. For review later, describe how a reviewer gets an invite.
   - Ads: no ads.
   - Content rating: fill in the questionnaire (no violence, no gambling; users can talk to each other in chats).
   - Target audience: **18+** (or 13+). Don't pick under-13 ages: that brings in the Families policy.
   - **Data safety**: see below.
   - **Health apps**: see below.
   - Account deletion: in-app yes; web link `https://fitness-410166582326.europe-west1.run.app/delete-account`.
6. **Store listing**: short and full description, 512×512 icon (`frontend/public/icon-512.png`), a 1024×500 feature
   graphic and at least 2 phone screenshots.

### Data safety answers

- Collects data: **yes**. Encrypted in transit: **yes**. People can ask for deletion: **yes** (in app and web link).
- Shared with third parties: **no** (Google Cloud, Firebase and Anthropic are service providers working for the app, which
  Play doesn't count as sharing).
- Collected, all **required for app functionality**, none for ads or analytics:
  - Personal info: name, email address, user IDs (Google sign-in).
  - Health and fitness: health info (body details, food, sleep and what people log) and fitness info (steps, workouts).
  - Messages: other in-app messages (group and private chats).
  - Photos (meal and chat photos). Barcode pictures never leave the phone.
  - Location: **not collected**. GPS positions are used on the phone to add up a distance and never leave it.
  - App activity: other user-generated content (goals, plans).
  - Device or other IDs: the notification address of the phone.

### Health apps declaration (Health Connect)

- Feature: **Activity and fitness** (fitness tracking with friends' groups).
- `READ_STEPS`: "Shows the user's daily steps in their private daily log and counts them towards their own step goal,
  score and streak, so they don't have to type them in. Only hourly totals for the last 7 days are read, while the app
  is open."
- `READ_EXERCISE`: "Adds the user's workouts (type, start and end time) to their private training log, so they don't
  have to type them. Workouts they already typed are not added twice."
- `READ_DISTANCE`: "Shows how far the user's runs, walks and rides were in their private training log."
- Nothing is written to Health Connect, no background or history access is requested, data isn't sold, used for ads or
  shared with other people. Groups only see how many daily goals someone met.

## iPhone

The iPhone app shares all of this: see [ios-app.md](ios-app.md).
