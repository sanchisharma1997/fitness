// The phone app (Capacitor). It shows the live website and adds what only an app can do: Google sign-in on the
// phone, notifications, and steps and workouts from Health Connect. See ../docs/android-app.md.
//
// The app loads the live site rather than a copy of it, because the site and its server change together several
// times a day. app-shell/ only holds the page shown when the phone is offline.
//
// APP_SERVER=http://localhost:8080 makes a TEST build that loads a copy running on this computer (with
// `adb reverse tcp:8080 tcp:8080`). Never upload a build made that way: scripts/android-release.sh refuses to.
const LIVE = 'https://fitness-410166582326.europe-west1.run.app'
const test = process.env.APP_SERVER || ''

export default {
  appId: 'com.fitnesssquad.app', // can never change once it's on Google Play
  appName: 'Fitness Squad',
  webDir: 'app-shell',
  server: {
    url: test || LIVE,
    cleartext: test.startsWith('http:'),
    errorPath: 'offline.html',
  },
  android: {
    appendUserAgent: 'FitnessSquadApp',
  },
  plugins: {
    SocialLogin: {
      providers: { google: true, facebook: false, apple: false, twitter: false }, // no Facebook SDK, no ad ID
      logLevel: 1,
    },
    PushNotifications: {
      presentationOptions: ['badge', 'sound', 'alert'],
    },
  },
}
