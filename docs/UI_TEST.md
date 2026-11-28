# UI test script (click by click)

A browser run-through of every flow, as each of the four users, with all four sample PDFs and our own
fixtures. Each step has what to do (**Do**) and what you should see (**Expect**). If anything differs, note
the step number.

## Setup

1. Start from an empty database:
   `.venv/bin/python scripts/init_db.py --reset --confirm <project-ref>`.
   This leaves only the four users and an empty bucket.
2. Open the app, either `http://127.0.0.1:8000` (after `.venv/bin/uvicorn app.main:app`) or the live URL.
   On Render's free tier the first page can take up to a minute while the service wakes up.
3. Use two browser windows: a normal one and a private one, so two users can be logged in at once.
4. Logins: `creator1`, `creator2`, `approver1`, `lead1`. Every password is the `SEED_PASSWORD` value.
5. Files: `samples/sample_1..4_*.pdf` and `tests/fixtures/fixture_1..5_*.pdf` (regenerate the fixtures with
   `.venv/bin/python scripts/make_fixtures.py`).

Throughout:
- Dates show as DD-MM-YYYY.
- Money shows as ₹1,24,500.00.
- History times are India time.
- No page should ever show raw `{...}` text or a stack trace.

---

## A. Logging in

| # | Do | Expect |
|---|---|---|
| A1 | Open the app. | You land on the login page: a centred card "PEP Brands · Purchase Orders", the subtitle "Upload, check and approve POs", and under the form "Demo accounts: creator1, creator2, approver1, lead1. The password is in the README." The tab shows the blue PO icon. |
| A2 | Log in as `creator1` with a wrong password. | Red message "Wrong username or password." |
| A3 | Log in as `nobody` with any password. | The same message, word for word. |
| A4 | Log in as `creator1` properly. | A dark page. Four compact tiles at the top (Draft, Waiting for approval, Approved, Rejected), each a small label with a coloured dot over a large 0. Below them, "My POs (0)" with the empty state "No POs yet. Upload your first PO." and an **Upload a PO** button: the only one in the card, besides the top-bar link. The dark top bar shows the app name, `creator1` with a "Creator" chip, "Upload a PO" and **Log out**. There is no "Waiting for my decision" section. |

## B. creator1: a clean digital PO (sample 1)

| # | Do | Expect |
|---|---|---|
| B1 | Upload a PO → drag `sample_1_digital.pdf` onto the dashed drop zone (or click it and choose the file) → **Upload and read**. | Before uploading, the zone shows `sample_1_digital.pdf (42 KB)`. While it works, the button reads "Reading the PDF..." and can't be clicked again. Then the PO page opens. Blue note "Filled in from the PDF's text layer…". Badges **Draft** and **Read from the PDF**. |
| B2 | Check the header. | PO number `PO-2026-001`, date `15-11-2026`, vendor `ABC Industries`, total `₹2,54,200.00`. |
| B3 | Check the line items. | 5 rows. Row 4 is `MC-027`, "Coffee Body Scrub with Arabica Extract and Walnut Shell 250g" (the wrapped line is joined), qty `150`, `₹210.00`, `₹31,500.00`. No red fields. Under the table, a green box with a tick: "Lines add up to ₹2,54,200.00 · PO total ₹2,54,200.00". |
| B4 | Click **Open original PDF**. | The PDF opens in a new tab. |
| B5 | Click **Save changes** without changing anything. | The button reads "Saving..." for a moment, then green "Saved." All values unchanged. |
| B6 | History timeline. | One entry with a grey dot: today's date and time in IST, "**Uploaded** by creator1", and the remark "Uploaded sample_1_digital.pdf, read from its text layer", with today's time in IST. |
| B7 | Back to the list. | PO-2026-001 shown as **Draft**. |

## C. creator1: the duplicate (sample 3)

| # | Do | Expect |
|---|---|---|
| C1 | Upload `sample_3_resent.pdf` (the signed copy of sample 1). | You stay on the upload page. Red message: "PO number PO-2026-001 already exists. This PO is already in the system (perhaps an earlier or signed copy), so nothing was saved." |
| C2 | Back to the list. | Still only one PO-2026-001. |

## D. creator1: a total that doesn't add up (sample 2)

| # | Do | Expect |
|---|---|---|
| D1 | Upload `sample_2_mismatch.pdf`. | PO-2026-003, `20-11-2026`, XYZ Cosmetics LLP, 3 lines. The **PO total** box is red with the message "The line totals add up to ₹1,24,500.00, but the PO total says ₹1,42,500.00." Under the table, a red box with a cross: "Lines add up to ₹1,24,500.00 · PO total ₹1,42,500.00". At the top, a yellow "Issues to fix before this PO can be submitted (1)" list. Clicking its item puts the cursor in the PO total box. |
| D2 | Click **Submit for approval** without fixing. | Red banner "This PO can't be submitted until these are fixed." The total stays red. Status is still Draft. |
| D3 | Change the PO total to `1,24,500` → **Save changes**. | Green "Saved." The red goes. The total shows `₹1,24,500.00`. |
| D4 | **Submit for approval**. | Green "Submitted for approval." Badge **Waiting for approval**. All fields become read-only, the buttons go, and a note says it's waiting for an approver. |

## E. Typing values: dates and money

Use a fresh draft (upload `fixture_1_order_no.pdf` as creator1 if you have none). Save after each change.

| # | Do | Expect |
|---|---|---|
| E1 | PO date `05.11.2026` | Saved; shows `05-11-2026` (5 November, not 11 May). |
| E2 | PO date `5 Nov 2026`, then `15/11/2026` | Both accepted; they show `05-11-2026` and `15-11-2026`. |
| E3 | PO date `31-02-2026` | Red: "'31-02-2026' is not a date we can read (use DD-MM-YYYY)." Red banner "Some values couldn't be read. Nothing was saved." |
| E4 | PO total `Rs. 124500`, then `INR 1,24,500`, then `124,500` | All accepted and all shown as `₹1,24,500.00`. |
| E5 | PO total `12,34` or `abc` | Red "…is not an amount we can read." Nothing saved. |
| E6 | Line quantity `0` or `-5` | Red "Must be greater than 0." Nothing saved. |
| E7 | **+ Add line**, fill SKU `XX-1`, qty `2`, unit price `100`, line total `250` → Save | Saved. That line total is red: "Line N: 2 x ₹100.00 = ₹200.00, but the line total says ₹250.00." The PO total is red too (lines no longer add up). Click **Remove** on the row → Save → the red goes. |
| E8 | Type `<b>Bold</b> Vendor` as the vendor → Save | It shows literally as `<b>Bold</b> Vendor`, not in bold. Text is never treated as HTML. |
| E9 | Change the PO number to `PO-2026-001` (creator1's sample 1) → Save | Red on the PO number: "PO number PO-2026-001 already exists." Nothing saved. Change it back. |

## F. creator2: an unreadable scan (sample 4) and privacy

Log in as `creator2` in the private window.

| # | Do | Expect |
|---|---|---|
| F1 | Home. | "My POs" is empty. creator1's POs are not listed. |
| F2 | Paste creator1's PO page address (e.g. `/po.html?id=1`) into the address bar. | Red "PO not found." (the same answer as for a PO that doesn't exist). |
| F3 | Upload `sample_4_garbled.pdf`. Then reload the page. | Yellow banner "We couldn't read this PDF automatically. Please type the details in.", with the detail that it looks like a scanned page. After the reload it says "These details weren't filled in from the PDF. Please type them in from the original PDF." Badge **Typed in by hand**. All four header fields are empty and red. Under the table: "Line items not checked". |
| F4 | **Open original PDF** and type the details from it: PO number `PO-2026-005`, date `22/11/2026`, vendor `Green Leaf Naturals`, total `Rs. 1,91,400.00`. Add 4 lines: `HY-305` Niacinamide Face Toner 150ml, `600`, `88`, `52,800`; `HY-311` Ceramide Moisturiser 50g, `450`, `132`, `59,400`; `MC-042` Coffee Lip Balm 4.5g, `1,200`, `28.50`, `34,200`; `HY-320` Hyaluronic Sheet Mask 25ml, `1,000`, `45`, `45,000`. Then **Save changes**. | Saved. No red. Date `22-11-2026`. The line totals add up to ₹1,91,400.00 and match. |
| F5 | **Submit for approval**. | Waiting for approval, read-only. |

## G. approver1: deciding

Log in as `approver1`.

| # | Do | Expect |
|---|---|---|
| G1 | Home. | No "My POs" and no upload link. Rows are separated by thin lines and turn a shade lighter on hover; clicking anywhere on a row opens the PO. "Waiting for my decision (2)" lists PO-2026-003 (creator1) and PO-2026-005 (creator2), with a "Created by" column. Drafts are not listed. |
| G2 | Open PO-2026-003. | Read-only form, a comment box, **Approve** and **Reject**. No Save or Submit. |
| G3 | Click **Reject** with the comment empty (or only spaces). | Red on the comment box: "A reason is required to reject a PO." Nothing changes. |
| G4 | Comment `Total was changed from 1,42,500. Confirm with the vendor.` → **Reject** → OK. | "Rejected. The creator can now fix it and resubmit." Badge **Rejected**. |
| G5 | Open PO-2026-005 → **Approve** → OK (the confirm shows the PO number and ₹1,91,400.00). | Its banner says "These details were typed in by hand from the original PDF." The button reads "Approving..." for a moment, then "Approved." A green banner "Approved by approver1 on …". Read-only, no buttons. |
| G6 | Home. | Both POs are now under "Decided". |

## H. creator1: fix and resubmit after rejection

Log in as `creator1`.

| # | Do | Expect |
|---|---|---|
| H1 | Home → filter "Rejected (fix and resubmit)". | Only PO-2026-003. |
| H2 | Open it. | A red banner at the top: "Rejected by approver1 on <date time>. Reason:" with the comment from G4. The form is editable again. |
| H3 | Change the vendor or a value → **Resubmit for approval**. | "Resubmitted for approval." History: Uploaded → Submitted for approval → Rejected (with the reason) → Resubmitted for approval, each with who and when. |

## I. lead1: creator and approver, never of their own PO

Log in as `lead1`.

| # | Do | Expect |
|---|---|---|
| I1 | Home. | Both sections: "My POs (0)" with its empty state, and "Waiting for my decision" (PO-2026-003). The top bar's chip says "Creator and Approver". |
| I2 | Upload `fixture_4_serial_column.pdf`. | `HY/26/0042`, date `05-11-2026`, vendor `Crystal Containers Pvt Ltd`, 2 lines. "Glass Jar 50g Pack of 6", qty `200`, `₹540.00`, `₹1,08,000.00`: the "6" stays in the description. Total `₹1,26,000.00`, no red. |
| I3 | **Submit for approval**. Then go Home. | HY/26/0042 is in your own "Waiting for my decision" list, with the note "You created this PO, so another approver must decide it." |
| I4 | Open it. | No Approve or Reject buttons. A note says another approver must decide. |
| I5 | Open PO-2026-003 (creator1's) → **Approve** → OK. | Approved. lead1 can decide other people's POs. |

## J. Our own fixtures

As `creator1`:

| # | Do | Expect |
|---|---|---|
| J1 | Upload `fixture_1_order_no.pdf`. Skip this if you already used it in E; it then gives a 409. | `SUP-4471`, `15-11-2026`, Shree Packaging Works. Line 3 "Front Label Coffee Range Gloss Finish 80x60mm" (wrapped line joined). Total `₹1,24,500.00` from "Total Amount". No red. |
| J2 | Upload `fixture_2_purchase_order_no.pdf`. | `PO/2026/118`, date `05-11-2026` (from 05.11.2026), Green Leaf Naturals. Line 2's total is red: "Line 2: 30 x ₹95.00 = ₹2,850.00, but the line total says ₹28,500.00." The quantity was mistyped. The totals still match. |
| J3 | In J2, change line 2's qty to `300` → Save. | The red goes. **Submit for approval**: it goes to the approvers (used in K). |
| J4 | Upload `fixture_3_no_lines.pdf`. | `PO-2026-200`, Bright Print Studio, `₹85,000.00`. No rows. Under the table: "Line items not checked" (a warning, not red). **Submit** works. |

| J5 | Upload `fixture_5_not_a_po.pdf` (a CV, not a PO). | Yellow banner: "This PDF's text doesn't look like a purchase order. No PO number, date or total was found. Check you picked the right file, or type the details in." It does **not** say "couldn't read". Badge **Typed in by hand**, all fields empty. |

## K. Two approvers at once

Use PO/2026/118 from J3: creator1's PO, SUBMITTED, which both approver1 and lead1 may decide.

| # | Do | Expect |
|---|---|---|
| K1 | Window 1: `approver1` opens PO/2026/118. Window 2: `lead1` opens the same PO. | Both see Approve and Reject. |
| K2 | Approve in window 1. Then approve in window 2, which still shows the old page. | Window 2: red "Only a SUBMITTED PO can be approved; this one is APPROVED." The page refreshes to show it approved by approver1. History has exactly one "Approved". |
| K3 | As `approver1`, approve lead1's HY/26/0042 from I3. | Approved. lead1's own PO was decided by someone else. |

## L. Ending sessions

| # | Do | Expect |
|---|---|---|
| L1 | Click **Log out**. Then press the browser's Back button and reload. | Sent to the login page; the old page's data doesn't load. |
| L2 | Log in as `creator1` in both windows. Log out in one, then click anything in the other. | The other window is sent to login too: logout ends every session of that user. |

## M0. Layout and keyboard (any page)

| # | Do | Expect |
|---|---|---|
| M0.1 | Press Tab repeatedly on the login, list, upload and PO pages. | Every link, button and field shows a clear blue focus ring. On the upload page the whole drop zone gets the ring when its file input is focused. |
| M0.2 | Make the window about 800 px wide (tablet). | The PO header fields go from two columns to one. The top bar wraps. The line-items table scrolls sideways instead of squashing. |
| M0.3 | On a PO page, look at the buttons. | They sit together in one bar at the bottom of a card. Submit and Approve are light primary buttons (near-white with dark text), Save is a dark bordered secondary button, and Reject is red. |
| M0.4 | Upload a `.txt` file, or a PDF over 5 MB. | A message appears at once ("That isn't a PDF file…" / "That file is 6.0 MB, larger than 5 MB…") and nothing is sent. |

## M. Quick security look (optional)

| # | Do | Expect |
|---|---|---|
| M1 | DevTools → Console on every page. | No errors and no "Content Security Policy" violations. |
| M2 | DevTools → Network → any page → Response headers. | `Content-Security-Policy: default-src 'self'; frame-ancestors 'none'` and `X-Content-Type-Options: nosniff`. |
| M3 | View source of any page. | Only `<script src="/app.js">`. No inline script, no `style=`. |

## Afterwards

Reset again (`init_db.py --reset --confirm <project-ref>`) so the live app holds only the four users.
