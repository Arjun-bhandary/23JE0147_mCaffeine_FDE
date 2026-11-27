# Runbook: "Approve is failing on Monday, and 12 POs need clearing by noon"

1. **Open `https://<app>.onrender.com/health`.**
   - 200: the app and the database are up. Go to 3.
   - 503 or a long wait: go to 2. The free tier sleeps, so the first request can take about 60 s; retry once.
2. **Database (503).** In the Supabase dashboard:
   - Project paused (free projects pause after about a week idle): click Restore and wait for `/health` to
     return 200.
   - Connections at the limit: restart the Render service (it holds at most 4) and make sure nothing else is
     connected.
3. **Ask for the exact red message on the approver's screen.**
   - "Only a SUBMITTED PO can be approved…" (409): someone already decided it. Refresh.
   - "You can't approve a PO you created" (403): lead1 on their own PO. Another approver must do it.
   - "Only approvers…" (403): logged in as the wrong user.
   - A 500 ends with "(Reference: abc123ef)". Note that id.
4. **Render → Logs.** Search for the error id, or for `approve`.
   - Every request is one line, e.g. `POST /api/pos/12/approve 500 83ms user=3`. The traceback is logged
     under the same error id.
   - `Database unavailable on …` means a DB problem: go to 2. `Storage … failed` affects PDFs, not approvals.
5. **Render → Environment.** Check the values are set:
   - `DATABASE_URL`: the session pooler, port 5432;
   - `SESSION_SECRET`: if it changed, everyone was logged out, so log in again;
   - the three `SUPABASE_*` variables.
   Changing a value redeploys, so note the time.
6. **Render → Events.** If a deploy went out since Friday and the failures started with it, roll back to the
   previous deploy, confirm `/health` returns 200, clear the 12 POs, then fix forward.
7. **Prove it's fixed.** Approve one PO in the browser, check its history shows "Approved" with today's
   time, then tell Finance to carry on.
