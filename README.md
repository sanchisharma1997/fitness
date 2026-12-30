# Fitness Squad: get fit like a team

A phone-first web app for squads of friends, family and teammates: log your training, food, water and sleep, keep streaks going together, and race your groups to the weekly crown. Email reminders come with water-fact flashcards.

The name is set in `frontend/src/brand.js`, `backend/app/brand.py` and `frontend/index.html`. Coach Splash is the mascot and group-chat coach.

- **Frontend:** Vue 3 + Vuetify (`frontend/`)
- **Backend:** Python FastAPI (`backend/`)
- **Database:** MySQL
- One Docker image serves both the API (`/api/...`) and the built app.

## Run it locally

```bash
docker compose up --build
```

- App: http://localhost:8080 (on a phone on the same Wi-Fi: `http://<Mac's IP>:8080`)
- Test inbox (every email the app sends): http://localhost:8025
- A local "Test sign-in" box replaces Google sign-in until `GOOGLE_CLIENT_ID` is set.

Personal local settings go in `.env` (git-ignored):

```
ADMIN_EMAILS=you@gmail.com
APP_URL=http://192.168.1.68:8080
GOOGLE_CLIENT_ID=xxxx.apps.googleusercontent.com
```

## Tests

```bash
cd backend
pip install -r requirements-dev.txt
python -m pytest tests
```

They use a throwaway SQLite file. To test on Postgres 16, like production, set `TEST_DATABASE_URL=postgresql+psycopg://user:pass@host/testdb`.

## How it works

- **Your glasses belong to you.** Log once, and the same numbers show in every group you're in.
- **Groups:** anyone can create one (they become **owner**). Owners can make people **captains**. Owners and captains invite by email, share link or QR code, and remove members. **Members** log their own glasses.
- **My people:** you become friends when someone uses your invite link (new or already here) or accepts your email invite. Owners and captains can add friends, and people they share a group with, straight into a group; the person is told and can leave. Anyone who left by themselves, or blocked the other person, can't be put back without the link. The rules are in `backend/app/people.py`.
- **Invite-only:** you can sign in only if you're in `ADMIN_EMAILS`, have an email invite, or arrive through a group link or a friend's invite link. Everyone has their own invite link under **Me** and **Groups**, and can replace it to stop the old one.
- **Privacy page:** `/privacy` is public, and the Google sign-in screen links to it. Update it when the app starts storing or sharing something new.
- **App admin** (`ADMIN_EMAILS`): sees everyone and can remove access.
- **Private health area** (only the person themself can see it): body details with BMI, a food diary (typed, spoken or scanned from a barcode; counted by Claude, the built-in food list or Open Food Facts, which only gets the barcode number), steps, workouts, sleep, vitamins, body measurements over time and, for adults who switch it on, alcohol.
- **Daily goals** on the Today screen: water, protein, fibre, movement, sleep and vitamins. Each person picks which ones count and can change the targets. Alcohol and body measurements are never goals and never scored. Sleep, vitamins, alcohol and tape measurements are not sent to Claude; the newest weight updates the profile, which the plan coach uses.
- **Plan coach:** Claude writes 3 plans from the profile and goal. The person picks one and the day it starts (up to 60 days ahead), follows it day by day, and can ask for a review of each day. Only body details and logs go to Claude, never names or emails.
- **Match day:** the owner or a captain sets a match or event in any sport for the group (up to 5 coming up: pick a sport or type one), with a training focus. Everyone gets a countdown in their own time zone and says in, maybe or out. Anyone can also set a private big day on the Train page. The coach hears only the kind of event, the focus and how far away it is, inside the plan and review calls it already makes (`backend/app/matches.py`).
- **Training** (private): 70 workouts in 8 groups (`backend/app/workout_library.py`), several a day, with optional effort, sets, reps, weight, distance or intervals. Each person picks a level (easy, regular or hardcore); hardcore is for adults and adds personal records and weekly load. Every suggested exercise has a moving drawing with steps (`exercises.js`, `figure.js`), and runs, walks, rides and hikes can be measured with GPS while the app is open (`gps.js`; the route is never saved or sent). A planned rest day meets the movement goal up to twice a week, and an injury pause stops the training prompts. Nothing rewards training more. Groups see a workout only if the person shares it.
- **Time zones:** a day is always the person's own day, in the time zone under **Me**. The app offers to switch when the phone is in another zone. A group's day stays open until it is over for the last member.
- **Personal goals** (private): 75 Hard, getting ready for a baby (women / men), pregnancy week tracker with guidance, get stronger, get fit, lose weight, or your own goal. Daily checklists with notes; water, steps and workout boxes tick themselves.
- **Challenge groups:** a group can run one shared goal (75 Hard, get fit, strength, weight, or its own checklist). Members link their own goal; a live board shows day, today's ticks and streaks (numbers only, never notes). Pregnancy and baby-planning goals can't be shared.
- **Streaks:** the group streak counts a day when the group reaches 50% of its goal together AND at least half the members share a meal photo in the chat. A personal streak counts days in a row someone meets at least 60% of the goals they chose. Every 7 streak days earn a shield (up to 2), for people and for groups, and a shield covers one missed day. Groups see how many goals someone met and their streak, never which goals. The rules are in `backend/app/scores.py`.
- **Badges:** 25 achievements under **Me** and on Today, in `backend/app/badges.py`. They are kept for good, and private unless the person shows them (up to 3) to their groups. None reward weight, measurements, alcohol, eating little or taking tablets.
- **Weekly crown:** goes to whoever meets the biggest share of their own goals that week, so it's fair for everyone.
- **Chats:** one list of group and private chats with unread counts. Replies, reactions, ticks (sent, delivered, read), muting, and photos. The shared parts are in `backend/app/rooms.py` and `frontend/src/components/ChatRoom.vue`.
- **Notifications:** each person can turn them on per device (Web Push, `backend/app/push.py`). No extra setting is needed: the signing key comes from `SECRET_KEY`. iPhones need the app on the Home Screen first.
- **Chat extras:** owners/captains can switch Coach Splash off per group. Private one-to-one messages between friends and people who share a group (no AI). Snapchat-style "who's here / typing" pop-ups (each open chat checks in every 3 s).
- **AI safety:** every Claude call goes through `backend/app/ai.py`: shared app rules (cached), prompt-injection filter, `<user_input>` wrapping, off-topic refusal, structured answers only, daily caps per person. Chat photos are screened *before* anyone sees them (only food, drinks and workouts; selfies, documents and unsafe pics are blocked; unsafe attempts show up in Admin). Members can report a message; it hides until an owner/captain checks it.
- **Group chat:** members chat, share meal photos (only when they choose to), and Coach Splash (Claude) comments on photos, answers `@coach` questions, and posts a daily 7 pm group nudge (owners/captains can also tap "Nudge"). Claude sees `[P1]`-style placeholders, never real names. Shared photos are stored in MySQL (phones shrink them to ~100 KB). Daily limits keep Claude costs small.
- **Reminders:** each person picks every 1–6 hours, and a time window. They stop once the daily goal is hit.

## Settings for deployment (Google Cloud)

| Variable | What it's for |
|---|---|
| `INSTANCE_CONNECTION_NAME`, `DB_USER`, `DB_PASS`, `DB_NAME` | Cloud SQL (MySQL) connection over the unix socket |
| `DATABASE_URL` | Or a full database URL instead of the four above. Postgres works too: `postgresql+psycopg://user:pass@host/name` |
| `DB_POOL_SIZE`, `DB_MAX_OVERFLOW` | Optional. Database connections per instance (defaults 5 and 10). Use small numbers on a shared database |
| `SECRET_KEY` | Signs login tokens. Long and random, kept in Secret Manager |
| `GOOGLE_CLIENT_ID` | OAuth client (Web) for "Continue with Google". Add the site's URL to its authorised JavaScript origins |
| `ADMIN_EMAILS` | Comma-separated Gmail addresses that are always app admins |
| `APP_URL` | Public URL, used in invite links, QR codes and emails |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, `SMTP_FROM`, `SMTP_TLS` | Real email sending (Gmail SMTP with an app password, SendGrid, etc.) |
| `ANTHROPIC_API_KEY` | Claude key (keep it in Secret Manager). Turns on the food counter, the plan coach and day reviews. Without it, food is counted from the built-in list and the coach is off |
| `CLAUDE_MODEL` | Optional. Defaults to `claude-haiku-5-5`. |
| `TASK_KEY` | Secret for the reminder timer endpoint |
| `DEV_LOGIN` | **Never set in production.** Local test sign-in only |

**Reminder timer** (also sends the daily group nudges): create a Cloud Scheduler job that runs every 5 minutes and sends `POST {APP_URL}/api/tasks/reminders` with header `X-Task-Key: <TASK_KEY>`.

Tables are created automatically on first start.

## Going back to an earlier version

Undo the change with `git revert <commit>` and push it to `main`. That builds the earlier code and releases it with the current settings.

Do not send traffic back to a Cloud Run revision made before the database moved on 30 December 2026: those revisions are still linked to the old database server.
