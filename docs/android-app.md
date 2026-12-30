# The Android app

The app is the live website inside a [Capacitor 9](https://capacitorjs.com) shell, plus what only an app can do:

- **Google sign-in on the phone** (`@capgo/capacitor-social-login`, Android Credential Manager). Google blocks its web
  button inside apps. The phone asks for an ID token for the same *web* client ID, so `/api/auth/google` is unchanged.
- **Notifications through Firebase Cloud Messaging** (`@capacitor/push-notifications`). `push.notify()` sends to browsers
  (Web Push) and to phones (`backend/app/phone.py`). Water reminders go to the phone instead of email when someone has the app.
- **Steps and workouts from Health Connect** (`@capgo/capacitor-health`), read only, each time the app opens or comes back
  to the screen. The rules against double counting are at the top of `backend/app/health_sync.py`.

New people join on the website first: an invite link opens in the browser, not in the app. Once they have signed in
there, the app lets them in with the same Google account.

The app loads the live site (`frontend/capacitor.config.js`), so website changes reach the app without a new release.
A new app release is only needed when native parts change: a plugin, a permission, the icon or the Android version.
If a change needs a plugin the installed app doesn't have yet, check `Capacitor.isPluginAvailable()` first.

Where things are:

| What | Where |
|---|---|
| App helper (sign-in, notifications, Health Connect) | `frontend/src/phone.js` |
| Health Connect card | `frontend/src/components/PhoneHealthCard.vue` |
| Android project | `frontend/android/` (app ID `com.fitnesssquad.app`, can never change) |
| Permissions | `frontend/android/app/src/main/AndroidManifest.xml`: only `READ_STEPS` and `READ_EXERCISE`; the plugin's other 45 health permissions and the advertising ID are removed |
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

No Firebase key file is needed: once the Firebase project exists, give Cloud Run's own identity
`fitness-run@finhub-510316.iam.gserviceaccount.com` the role **Firebase Cloud Messaging API Admin** in it. Until then the app
works without notifications.

## Google sign-in clients (project `finhub-510316`, Google Auth Platform > Clients)

One Android client per signing key, package `com.fitnesssquad.app`. The consent screen and the web client are shared with
other apps: never change them.

- `Fitness Squad Android (debug)`: this computer's debug key, SHA-1 `EF:59:27:F5:6D:AC:A7:58:90:DD:DF:48:49:CA:4E:3C:4F:D6:66:7C`
- Still to add: the upload key (shown when `android-make-key.ps1` finishes) and Google Play's app signing key
  (Play Console > Test and release > App integrity > App signing).

## Google Play: internal testing checklist

1. **Developer account**: play.google.com/console, US$25 once, identity check. A personal account is fine.
   Before going public, a personal account needs a **closed test with at least 12 testers for 14 days**.
2. **Create app**: name Fitness Squad, app, free. Turn on **Play App Signing** (the default).
3. **Upload**: Test and release > Testing > Internal testing > Create release > upload `app-release.aab`.
   Add testers by email list (up to 100). They get a link to opt in, then install from Play.
   Raise `versionCode` in `frontend/android/app/build.gradle` for every upload.
4. **Sign-in client for Play's key**: copy the SHA-1 from App integrity > App signing and add an Android client for it (above).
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
  - Photos (meal and chat photos).
  - App activity: other user-generated content (goals, plans).
  - Device or other IDs: the notification address of the phone.

### Health apps declaration (Health Connect)

- Feature: **Activity and fitness** (fitness tracking with friends' groups).
- `READ_STEPS`: "Shows the user's daily steps in their private daily log and counts them towards their own step goal,
  score and streak, so they don't have to type them in. Only hourly totals for the last 7 days are read, while the app
  is open."
- `READ_EXERCISE`: "Adds the user's workouts (type, start and end time) to their private training log, so they don't
  have to type them. Workouts they already typed are not added twice."
- Nothing is written to Health Connect, no background or history access is requested, data isn't sold, used for ads or
  shared with other people. Groups only see how many daily goals someone met.

## iPhone

The iPhone app shares all of this: see [ios-app.md](ios-app.md).
