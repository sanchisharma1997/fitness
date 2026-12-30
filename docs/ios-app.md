# The iPhone app

The iPhone app is the same Capacitor app as Android (`frontend/capacitor.config.js`): it opens the live site and adds
Google sign-in on the phone, notifications, and steps and workouts from Apple Health. Nobody here has a Mac, so it is
built on a GitHub cloud Mac (`.github/workflows/ios.yml`) and installed through **TestFlight**, for our own group only
(internal testing: up to 100 people, no Apple review).

| Where | What |
|---|---|
| `frontend/ios/` | The Xcode project. Made once with `npx cap add ios`; `npx cap sync ios` refreshes the plugins. |
| `frontend/ios/App/fastlane/Fastfile` | Signs the app and uploads it to TestFlight. Runs on the cloud Mac only. |
| `.github/workflows/ios.yml` | Runs by hand (Actions tab) or on an `ios-v*` tag. Never on a push to main. |
| `scripts/ios-icons.py` | Makes the icon and launch screen from `frontend/public/icon-512.png`. |

Nothing secret is ever in this repo: certificates, profiles, `.p8` keys and Firebase's `GoogleService-Info.plist`
live in GitHub secrets or in a separate private repo.

## One-time setup

The Apple Developer account is an **individual** one (US$99 a year; Apple shows the account holder's legal name as the seller).

1. The **account holder** joins the Apple Developer Program on developer.apple.com or in the Apple Developer app on an iPhone
   (photo ID, legal name, two-factor sign-in on the Apple Account). Approval can take a couple of days.
2. The account holder, in App Store Connect > Users and Access: invites whoever runs the builds as **Admin**. They can do the rest.
3. developer.apple.com > Certificates, Identifiers & Profiles > **Identifiers** > + > App IDs > App:
   description `Fitness Squad`, explicit bundle ID **`com.fitnesssquad.app`**. Tick **HealthKit** and
   **Push Notifications**. Note the **Team ID** (top right, 10 characters).
4. Same page > **Keys** > +: name `Fitness Squad push`, tick **Apple Push Notifications service (APNs)**.
   Download the `.p8` (only possible once), note its Key ID. Keep it safe, never in the repo. It goes to Firebase later.
5. App Store Connect > Apps > + > New App: iOS, name `Fitness Squad` (it must be unique on the App Store; have a second
   choice), language English, bundle ID `com.fitnesssquad.app`, SKU `fitness-squad-ios`, Full Access.
6. App Store Connect > Users and Access > Integrations > App Store Connect API > **Team Keys** > +:
   name `GitHub builds`, access **Admin** (needed to create the signing certificate). Download the `.p8` (only once),
   note the **Key ID** and the **Issuer ID** shown above the table. If the tab asks, the account holder requests API access first.
7. GitHub: make an **empty private repo**, for example `<you>/fitness-ios-signing`. Then GitHub > Settings >
   Developer settings > Fine-grained tokens > new token: only that repo, **Contents: Read and write**, 1 year.
8. Google Cloud, project `finhub-510316` > APIs & Services > Credentials > Create credentials > OAuth client ID >
   **iOS**, bundle ID `com.fitnesssquad.app`. Note the client ID (`…apps.googleusercontent.com`). It isn't secret.
   Put it in **two** places: the GitHub variable in step 9, and a Cloud Run setting `GOOGLE_IOS_CLIENT_ID` on the
   `fitness` service (the deploy doesn't set it). Without the second one, the app says sign-in isn't set up for iPhones.
9. GitHub secrets on this repo > Settings > Secrets and variables > Actions
   (collaborators can add repository secrets):

   | Secret | Value |
   |---|---|
   | `APPLE_TEAM_ID` | Team ID from step 3 |
   | `ASC_KEY_ID` | Key ID from step 6 |
   | `ASC_ISSUER_ID` | Issuer ID from step 6 |
   | `ASC_KEY_P8_BASE64` | the step 6 `.p8`, base64: `[Convert]::ToBase64String([IO.File]::ReadAllBytes("AuthKey_XXXX.p8"))` |
   | `MATCH_GIT_URL` | `https://github.com/<you>/fitness-ios-signing.git` |
   | `MATCH_GIT_BASIC_AUTHORIZATION` | base64 of `<your GitHub name>:<token from step 7>` |
   | `MATCH_PASSWORD` | a long new password that encrypts the signing files. Keep a copy in a password manager. |
   | `FIREBASE_IOS_PLIST_BASE64` | later, for notifications: base64 of `GoogleService-Info.plist` |

   And one **variable** (Variables tab, not secret): `GOOGLE_IOS_CLIENT_ID` = the client ID from step 8.
10. Testers: App Store Connect > Users and Access > invite each person with the **Marketing** role (they need an Apple
    Account email). Then the app > TestFlight > Internal Testing > + group `Squad`, add them. Each installs the
    **TestFlight** app from the App Store and accepts the email.

## Building

- Actions > **iPhone app** > Run workflow > `check`: compiles without signing. Needs none of the above.
- First real build: `testflight` with **create signing** ticked. It creates the Apple Distribution certificate and
  the App Store profile and stores them, encrypted, in the private repo. Later builds: leave it unticked.
- Or push a tag: `git tag ios-v1.0.1 && git push origin ios-v1.0.1`.
- Apple takes 10–30 minutes to process a build; then the `Squad` group gets it in TestFlight.
- **A TestFlight build stops working 90 days after upload.** Run the workflow at least every two months.

## Notifications (after the Android base's Firebase project exists)

1. Firebase console > the Fitness Squad project > Add app > iOS, bundle ID `com.fitnesssquad.app`.
   Download `GoogleService-Info.plist`; put it in the `FIREBASE_IOS_PLIST_BASE64` secret (base64), never in the repo.
2. Project settings > Cloud Messaging > Apple app configuration > upload the APNs `.p8` from step 4 with its Key ID
   and the Team ID.
3. The app hands the page a Firebase address for the phone (`AppDelegate.swift`), so the server sends to iPhones the
   same way as to Android phones. Without the file, the app says notifications aren't ready.

## Apple Health

Read only: steps and workouts, nothing is ever written. The plugin (`@capgo/capacitor-health`, same as Android) reads
hourly step totals with Apple's statistics query, which counts iPhone and Apple Watch steps once, not twice. The server
applies the same rules as for Health Connect: a day's steps are the higher of typed and synced, never added, and the
daily caps still apply. iPhones never say whether someone refused access: no data just means nothing synced.

## Camera, location and invite links

Barcode scanning and GPS runs are website features; `Info.plist` holds the texts iPhones show when they ask. Opening
invite links in the iPhone app still needs an `apple-app-site-association` file with the Team ID and the Associated
Domains capability. Until then people paste the link on the sign-in page.

## Debugging without a Mac

- Most problems are in the website itself: reproduce them in Chrome on Windows, or in the Android app with
  `chrome://inspect`.
- TestFlight > Feedback and Crashes in App Store Connect: testers can send screenshots, and crashes are reported.
- Safari's Web Inspector needs a Mac. Only if an iPhone-only bug can't be found otherwise, rent a cloud Mac by the
  hour (paid: ask first).
