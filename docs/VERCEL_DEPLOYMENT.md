# Vercel deployment

Vercel serves the React console only. The API, database, scheduler, Telegram, Dellivery and Sarvam stay on Render and its services. `frontend/vercel.json` forwards `/api/*` to `https://artioq.onrender.com`, so the browser sees one site.

## Order

1. Push the commit that contains `frontend/vercel.json` to `main`.
2. In Render, open **artioq** and choose **Manual Deploy → Deploy latest commit**. Wait until <https://artioq.onrender.com/api/v1/system/info> shows the new revision. The chat page sends fields that revision `9ae0575` refuses, so do this before sharing the Vercel link.
3. In Vercel, on the free Hobby plan, choose **Add New → Project** and import `aravmittal123/artioq`.

| Setting | Value |
| --- | --- |
| Root Directory | `frontend` |
| Framework Preset | Vite |
| Install Command | `npm ci` |
| Build Command | `npm run build` |
| Output Directory | `dist` |
| Production Branch | `main` |
| Environment variables | None. Do not copy any value from Render. |

4. Deploy. Use the short production domain, `https://<project>.vercel.app`. Preview and generated deployment addresses can ask for a Vercel login.
5. Under **Settings → Deployment Protection**, check that the scope is not **All Deployments**. Open the link in a private window to confirm that it is public.

## Render settings

None change. Keep `PUBLIC_BASE_URL` and `ALLOWED_ORIGINS` at `https://artioq.onrender.com`, because the Telegram webhook, voice callbacks and cron-job.org use Render directly. Keep `ENABLE_VOICE` off.

## Why it is safe

- Sign-in uses a bearer token in the tab's session storage. There are no cookies, so there is no cookie domain to set and no cookie-based CSRF.
- Browser requests stay on the Vercel address, so CORS does not apply.
- API responses are never cached by Vercel. Workspace checks run on Render as before.
- `/internal/run-jobs` is not forwarded.
- Tokens are kept per address. Someone signed in on Render signs in again on Vercel.
- Customer chat links are relative. A link copied from the Vercel console opens on Vercel, and links already shared on Render keep working.

## Check after deploying

1. `/api/v1/system/info` on the Vercel address shows the same revision as Render.
2. `/try`: choose a case, reply, confirm, then refresh.
3. `/start`: open the guest console and refresh `/app/queue`, `/app/conversations`, `/app/analytics`, `/app/evaluation` and `/app/integrations`.
4. `/signin` with the owner account.

## Limits

- If Render sleeps, the first request waits for it. Vercel gives up after 120 seconds.
- Render must stay up. Vercel has no copy of the API.
- A push to `main` updates Vercel by itself, but Render may need a manual deploy. Deploy both together.
- New guest workspaces are limited to 12 per visitor in 10 minutes. This relies on Render passing on the visitor address that Vercel sends. If it does not, visitors through Vercel share limits.

## Roll back

In Vercel, promote an earlier deployment or delete the project. Render keeps serving the full site at its own address either way.
