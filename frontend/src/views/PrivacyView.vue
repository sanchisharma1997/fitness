<script setup>
// Public page (no sign-in needed). Google links to it from the sign-in screen, so keep it true:
// update it whenever the app starts storing or sharing something new.
import { APP_NAME } from '../brand'
import { session } from '../api'
</script>

<template>
  <section class="band">
    <v-container class="narrow">
      <v-btn variant="text" prepend-icon="mdi-arrow-left" class="px-0 mb-1" :to="session.token ? '/me' : '/login'" color="white">Back</v-btn>
      <h1 class="fun-title">Privacy</h1>
      <p class="mb-0">What {{ APP_NAME }} keeps, who sees it, and how to have it removed.</p>
    </v-container>
  </section>

  <v-container class="lift narrow">
    <v-card class="chunky pa-6 words" elevation="0">
      <h2 class="fun-title">When you sign in</h2>
      <p>You sign in with Google. Google gives us your name, email address and profile picture. We never see your Google password, and we can't read your email, contacts or files.</p>

      <h2 class="fun-title">What we keep</h2>
      <ul>
        <li>Your name, email address, picture, time zone and settings.</li>
        <li>What you log: water, food, activity and goals, and, if you choose to add them, sleep, vitamins, body measurements, alcohol and other body and health details.</li>
        <li>Your training: workouts with any sets, weights, distances or notes you add, your level, rest days, and the dates of any time off for an injury or illness (never the reason).</li>
        <li>Matches and events your group sets, whether you're in, maybe or out, and your own big day if you add one.</li>
        <li>Messages and photos you send to a group or a friend.</li>
        <li>Who your friends are in the app, and who added you to a group.</li>
        <li>How far you've read in each chat, your reactions, and which chats you muted.</li>
        <li>If you turn notifications on: an address your browser, or Firebase in the phone app, gives us for that device. Signing out or turning them off removes it.</li>
        <li>In the phone app, if you connect Health Connect (Android) or Apple Health (iPhone): your steps and exercise sessions (see below).</li>
        <li>If you track a run, walk, ride or hike with GPS: how far you went and how long it took. Your phone works that out itself. The places you pass are never saved and never leave your phone.</li>
      </ul>

      <h2 class="fun-title">Health Connect and Apple Health (phone app)</h2>
      <p>If you choose to connect Health Connect on Android, or Apple Health on an iPhone, the app reads these from it, only while you're using the app:</p>
      <ul>
        <li><b>Steps</b>: how many you took each hour, for the last 7 days.</li>
        <li><b>Exercise sessions</b>: the kind of workout and when it started and ended, and how far you went, for the last 7 days.</li>
      </ul>
      <p>It never writes anything to them and never reads any other health data, such as heart rate, weight, sleep or location.</p>
      <p>What it's used for: filling in your daily steps and your workout log, so you don't have to type them, and counting them towards your own goals, score, streak and badges. If you typed more steps than your phone counted, your number stays, and a workout you already typed isn't added twice. If you ask the coach for a plan or a review of your day, it sees that day's steps and workouts like the rest of your log (see Anthropic below).</p>
      <p>Your groups never see your steps or workouts from there, only how many of your daily goals you met and your streak. This data is never sold, never used for ads, and never shared with anyone else.</p>
      <p>It's sent to our server over an encrypted connection and kept with the rest of your log until you delete it or your account. Pressing Stop in the app, or removing the app's access in Health Connect or Apple Health, stops any new reading. What was already brought in stays until you delete it.</p>

      <h2 class="fun-title">Who can see it</h2>
      <ul>
        <li><b>Your groups</b> see your name, picture, glasses of water, how many of your daily goals you met (like 4 of 5, never which ones), your streak, any badges you choose to show, the progress of any group challenge you join, whether you're in, maybe or out for a match, and what you post in the chat.</li>
        <li><b>Your friends</b> see your name and picture, and can message you. You become friends when someone uses your invite link or accepts your email invite to a group. Friends and people you share a group with can add you to a group they run. The app tells you who added you, and you can leave at any time.</li>
        <li><b>People in a chat with you</b> see when you have it open, when you're typing, and whether their messages reached you and were read.</li>
        <li><b>Only you</b> see your steps, big day, workouts, records, training load, level, rest days and time off, unless you share a workout to a group yourself. The same goes for your food diary, sleep, vitamins, alcohol, weight, measurements and other body details in the app.</li>
        <li><b>The app's admin</b> sees a list of the people using the app, with their email and when they were last active. They can remove accounts.</li>
        <li>The people who run the app's server look after the database, so they could technically reach what is stored in it.</li>
      </ul>
      <p>We don't sell your information, and there are no ads.</p>

      <h2 class="fun-title">Services that help run the app</h2>
      <ul>
        <li><b>Google</b> handles sign-in, hosts the app and its database in the European Union, sends our emails and supplies our fonts.</li>
        <li><b>Anthropic (Claude)</b> helps when you use a smart feature. To count a meal, write a plan, review your day or check a goal, it gets the text or photo you give it and the details it needs, such as your age, height, weight, food notes, training level, favourite workouts, whether your training is paused, the kind of match or event you're training for with its focus and how far away it is, or that day's log. Workout notes, weights lifted and records are not sent. In group chats, it checks each photo before others see it, and reads recent messages when the coach replies. Your email address is not sent.</li>
        <li><b>Open Food Facts</b>, a free food database, gets the number when you scan a barcode, but nothing about you. The picture from your camera stays on your phone.</li>
        <li><b>Your browser's maker</b> (Google, Apple, Microsoft or Mozilla) delivers notifications if you turn them on. The text is scrambled so that only your device can read it.</li>
        <li><b>Google Firebase</b> delivers notifications to the phone app if you turn them on there. It gets the notification's title and text, such as who wrote and the start of the message, or how many glasses of water you've had, but nothing else about you.</li>
      </ul>

      <h2 class="fun-title">On your phone or computer</h2>
      <p>We store your sign-in and a few settings, such as sounds on or off, in your browser or the app. We don't use advertising or tracking cookies, and the app doesn't use an advertising ID.</p>

      <h2 class="fun-title">Changing or removing it</h2>
      <p>You can delete meals, workouts and goals, change your details and leave groups in the app.</p>
      <p>You can delete your account and everything in it yourself: in the app or on the website, go to <b>Me</b>, then <b>Delete my account</b>, or open <RouterLink to="/delete-account">the delete account page</RouterLink>. It's removed straight away and can't be undone. Groups you started pass to another member. You can also ask the app's admin, or write to the contact email shown on the Google sign-in screen. We keep your information until then.</p>

      <p class="text-medium-emphasis text-body-2 mb-0">{{ APP_NAME }} is for fun and healthy habits. It isn't medical advice. Last updated 30 December 2026.</p>
    </v-card>
  </v-container>
</template>

<style scoped>
.narrow { max-width: 720px; }
.words h2 { margin: 22px 0 6px; }
.words h2:first-child { margin-top: 0; }
.words ul { padding-left: 22px; margin-bottom: 12px; }
.words li { margin-bottom: 6px; }
</style>
