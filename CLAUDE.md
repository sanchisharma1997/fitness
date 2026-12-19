# Fitness Squad: rules for Claude

## Shipping: straight to main, as few PRs as possible
- **Every push to `main` goes live by itself.** `.github/workflows/deploy.yml` builds the app, tests it on Postgres and puts it on Google Cloud Run in a few minutes. Live site: https://fitness-410166582326.europe-west1.run.app
- **Don't open a pull request by default.** When a change is finished and checked, commit it and push it to `main`. This applies to everyone working on this repo.
- Open a PR only when the person asks for one, or when a change deletes or rewrites data people have saved. Put related work in one PR, never a chain of small ones.
- Push finished work only: real people use the live site. If something is half done, keep it local or hide it in the app.
- If you are on another branch or in a worktree, bring the work up to date and push it to main: `git fetch origin && git rebase origin/main && git push origin HEAD:main`. Never force-push `main`.
- After pushing, follow the deploy with `gh run watch` and tell the person whether it is live. If it fails, the old version stays live: read `gh run view --log-failed`, fix it and push again.
- Never deploy by hand with `gcloud run deploy`. The workflow compares each change with the version it last put live.

## Before you push
With Docker running, run the same check the deploy runs:

```bash
docker build -t fitness:new . && bash scripts/smoke-test.sh fitness:new
```

If you add or change a main feature, update `scripts/smoke_test.py` to cover it.

## Database
- The live site uses **Postgres 16**. `docker compose` uses MySQL, so code must work on both.
- New tables are created at startup. **Existing tables are not changed by editing `models.py`.** For a new column, also add a startup step in `create_tables()` in `backend/app/main.py` that adds the column only if it is missing. Make it nullable or give it a database default. The deploy stops if this is forgotten.
- The old version keeps running while the new one starts, so only add things. Don't rename or drop a column or table in the same push that stops using it.
- The database is small and shared with other apps. Don't raise the pool size or the number of instances.

## Safety
- **This repo is public.** Never commit passwords, keys, `.env` files or anyone's personal data. Live settings are in Google Cloud: if a change needs a new one, tell the person which, because the deploy does not set it.
- Never turn on `DEV_LOGIN` on the live site.
- **Days follow each person's own time zone.** On the server use `user_today(user)` and `local_day(user, utc)`, in the app use `frontend/src/clock.js`. Never use the server's or the phone's date for "today".
- Health data is private to each person. Groups never see it.
- Every Claude call goes through `backend/app/ai.py`.
