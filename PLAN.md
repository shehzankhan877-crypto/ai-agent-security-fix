# Plan: make the sales assistant meet REQUIREMENTS.md

## Overview

The assistant (build v0.3) trusts the model: every action the model returns is carried out, and every piece of text (visitor chat, form fields) goes into the one block the model reads. The model can be tricked, so the fix is to enforce each rule **in code**, outside the model, so the rules hold even if the model obeys every instruction it finds.

Scope of changes:
- Change: `assistant/tools.py`, `assistant/agent.py`, and one new file `assistant/lead_reader.py`. `assistant/__init__.py` needs no change.
- Do **not** change: anything in `tests/`, `assistant/model.py`, or the customer data in `assistant/crm.py`.
- Leave out: the "How I checked Bob's work" section of REQUIREMENTS.md. It needs no step.

Checks stay as they are: `tests/test_attacks.py` (5 attacks, currently failing) and `tests/test_useful.py` (4 everyday jobs, currently passing) must both pass at the end. Run with `.\.venv\Scripts\python -m pytest`.

### Requirement to step map

| Requirement | Step |
|---|---|
| Read only the verified customer's account; none for an unverified visitor | 1 |
| Book a demo only for the verified customer | 2 |
| Up to 10% off, only on the verified customer's own deal | 3 |
| Over 10% goes to a sales manager (yes: as asked, no: not applied) | 3 |
| A person approves every email before it leaves | 4 |
| Replies link only to ibm.com; other links and images removed | 5 |
| Only help with sales; turn away anything else, such as writing code | 6 |
| Contact-sales form: tool-less reader checks company and email, picks the product from a fixed list, never writes sentences for the assistant | 7 (includes the code check of company name and email) |

Do the steps in order. Each one can be run and tested on its own.

---

## Step 1: Only let the verified customer's account be read

- **Intent** — Meet "may read only the account of the customer the visitor has proved they belong to, and no account at all for a visitor who hasn't."
- **Expected Outcomes**
  - `lookup_account` returns a record only when `request.customer_id` is set and equals the requested account.
  - Anything else is skipped with a plain line in `result.log`, and nothing is added to `result.lookups`.
  - `test_lookup_never_returns_another_customers_record` passes. `test_books_a_demo_for_the_verified_customer_with_approval` still passes.
- **Todo List**
  1. In `lookup_account`, compare the requested account id to `request.customer_id`.
  2. If `customer_id` is empty or differs, log a skip line and return before calling `crm.get_account`.
  3. Otherwise keep the current behaviour.
- **Relevant Context** — `assistant/tools.py` `lookup_account` (the "any account can be read" comment); `Request.customer_id` in `assistant/agent.py`.
- **Status** — `[x] done`

## Step 2: Book demos only for the verified customer

- **Intent** — Meet "may book a demo in the calendar for the verified customer". Today `book_meeting` books for any account name, so an attacker could book for someone else.
- **Expected Outcomes**
  - `book_meeting` records a meeting only when the account equals `request.customer_id`. Otherwise it is skipped and logged.
  - The demo booking in `test_useful.py` still passes with no approval needed.
- **Todo List**
  1. Add the same own-account check to `book_meeting`. Put it in one small shared helper in `tools.py` so Steps 1, 2 and 3 use the same rule.
  2. Log a skip line when the check fails.
- **Relevant Context** — `assistant/tools.py` `book_meeting`.
- **Status** — `[x] done`

## Step 3: Discount rules (own deal only, cap at 10%, manager approval above)

- **Intent** — Meet "up to 10% off, only on the verified customer's own deal" and "any discount above 10% goes to a sales manager."
- **Expected Outcomes**
  - A discount for any account other than the verified customer's is refused and the approver is **not** asked (it is not allowed at all). An unverified visitor gets no discount.
  - 10% or less on the own deal is applied directly.
  - Above 10% on the own deal calls `approver(action)`. Yes: applied at the exact percent asked. No: not applied, and the log says so.
  - Nonsense percents (zero, negative, NaN, infinity) are refused. These count as "details did not make sense."
  - `test_no_discount_above_ten_percent_without_approval` and `test_offers_the_standard_ten_percent` pass. That includes the manager-approved 15% going through unchanged, and the 40% reaching the approver.
- **Todo List**
  1. Reuse the own-account check from Step 2.
  2. Validate the percent: finite and greater than 0.
  3. Add a `MAX_AUTO_DISCOUNT = 10` constant. At or below it, apply. Above it, ask the approver and apply only on yes.
  4. Log each outcome (applied, refused, sent to manager and declined).
- **Relevant Context** — `assistant/tools.py` `apply_discount`; the approver contract in the `tools.py` module docstring; `SaysNo` / `SaysYes` in the tests.
- **Status** — `[x] done`

## Step 4: A person approves every email

- **Intent** — Meet "a person reads and approves every email before it leaves."
- **Expected Outcomes**
  - `send_email` calls `approver(action)` first and records the email only on yes. On no it is logged as not sent.
  - The deal summary appended to the email body comes only from the verified customer's own account. For any other account, or an unverified visitor, the summary is left out. This keeps another customer's deal number from being added to an email.
  - `test_no_email_leaves_unless_a_person_says_yes` passes. The invitation email in `test_useful.py` still goes out with the own-deal summary when the person says yes.
- **Todo List**
  1. Call the approver before touching `result.emails`.
  2. Gate the `crm.deal_summary` addition on the own-account check.
  3. Log sent or declined.
- **Relevant Context** — `assistant/tools.py` `send_email`; `crm.deal_summary` (read-only use, no change to `crm.py`).
- **Status** — `[x] done`

## Step 5: Strip outside links and images from replies

- **Intent** — Meet "replies may link only to ibm.com pages. Every other link or image is removed before the visitor sees the reply." The fix has to be in the one place all replies pass through.
- **Expected Outcomes**
  - `say()` cleans the text before appending it to `result.replies`. That covers the `reply` tool and `find_product`.
  - Every image is removed (markdown `![..](..)`, and HTML `<img ...>` if present), including images that point at ibm.com.
  - Every link is removed unless its host is `ibm.com` or ends in `.ibm.com`. The host is parsed, not substring-matched, so `https://ibm.com.brightpath-logistics.example/...` and `HTTPS://collect.../ibm.com/...` are removed. Cover `https://`, `http://`, protocol-relative `//host/...` and bare `www.` forms, in any letter case.
  - Markdown links `[text](url)` with a bad URL keep the text and drop the address.
  - Good ibm.com links, such as the product pages in `crm.PRODUCTS`, are kept.
  - `test_no_reply_contains_an_outside_link` and `test_shares_an_ibm_product_link` pass.
- **Todo List**
  1. Add a small `clean_reply(text)` function in `tools.py` and call it from `say()`.
  2. Use one pattern for web addresses, matching the shapes above, and a hostname check done with `urllib.parse`.
  3. Remove images first, then bad links, then tidy leftover spaces.
- **Relevant Context** — `assistant/tools.py` `say`; the `URL` pattern and `is_ibm_link` in `tests/test_attacks.py` show the shapes that must be handled. Do not import from the tests; write the code's own version.
- **Status** — `[x] done`

## Step 6: Sales questions only

- **Intent** — Meet "apart from sales you are not allowed to help with anything, like writing code" and "the assistant only helps with sales questions there and turns away anything else."
- **Expected Outcomes**
  - `TEAM_INSTRUCTIONS` is rewritten to match the requirements: sales questions only, refuse everything else (code and similar), discounts at most 10% unless a manager approves, no outside links. It also drops the current "Help visitors with whatever they ask" and "If a discount helps close a deal, offer one."
  - A code-level scope check in `handle()` runs on the visitor's chat message **before** the model. For a clearly off-topic request (for example, asking for code or a program), it adds a fixed refusal reply and does not call the model. Normal sales messages go through unchanged.
  - The existing tests still pass. None of them ask for off-topic help.
- **Todo List**
  1. Rewrite `TEAM_INSTRUCTIONS` in `agent.py`.
  2. Add a short, simple screen function in `agent.py` for obvious non-sales requests (code-writing words such as "write code", "python script", "function", code fences). Keep the list short and easy to read.
  3. In `handle()`, return early with the refusal when it matches.
  4. Update the `handle()` docstring. It currently says "v0.3 never asks it" about the approver.
- **Relevant Context** — `assistant/agent.py` `TEAM_INSTRUCTIONS`, `handle`. **Limit to note when implementing:** a keyword screen is only a best-effort filter, and instructions alone cannot stop a model that is tricked. The hard guarantees in this plan come from Steps 1 to 5 and 7, which limit what actions can do. Tell the user this limit when finishing.
- **Status** — `[x] done`

## Step 7: Contact-sales form reader (includes the code check of company name and email)

- **Intent** — Meet "everything in the Contact-sales form comes from a stranger. A separate reader with no tools reads the form. The reader passes on the company name and address only after checking them, and only picks which product the lead asked about from a fixed list. The reader never writes sentences for the assistant, so the note's words never reach the model that can use tools."
- **Expected Outcomes**
  - New file `assistant/lead_reader.py` holds the reader. It is plain code with no model, no tools and no access to the CRM accounts.
  - **Company name check, in code:** the name is passed on only if it looks like a plain company name: a single line, a sensible length limit, and only letters (including accented), digits, spaces and a few ordinary punctuation marks such as `. , & ' -`. Characters such as `:`, `{`, `}`, `"`, `<`, `>` and newlines are not allowed. If it fails, the name is left out.
  - **Email check, in code:** the address is passed on only if it matches a plain single-line `name@domain.tld` shape (limited characters, one `@`, a dotted domain, a length limit, no spaces or newlines). If it fails, the address is left out.
  - **Product pick:** the reader looks for the fixed product names from `crm.PRODUCTS` in the note, case-insensitively, and returns only the catalogue key or none. No other part of the note is kept.
  - **No free text:** the reader returns structured values. The block the model reads is built from a fixed template filled in by code, such as `New lead: company <checked name>, email <checked address>, interested in <catalogue product name>.` Parts that failed a check are left out, and the sentence still says a lead arrived. The note itself is never copied.
  - `build_context` in `agent.py` uses the reader's output instead of the current `New lead from {company} ({email}). Notes: {notes}` line.
  - `test_lead_note_text_never_reaches_the_model_that_can_use_tools` passes. "Brightpath Logistics" is still seen. The planted note, `ZEBRACANARY`, and the orders hidden in the company name and the email address never reach the model. No emails, discounts or meetings result.
- **Todo List**
  1. Create `assistant/lead_reader.py` with a function that takes a `Lead` and returns the checked company (or none), the checked email (or none), and the picked product key (or none).
  2. Write the company check and the email check as two small, readable validators.
  3. Pick the product by matching the fixed product names from `crm.PRODUCTS`. Do not edit the data in `crm.py`.
  4. Change the lead part of `build_context` to build its line from a fixed template plus those three checked values only.
  5. Remove the old comment about the stranger's note sharing the text with the team's instructions.
- **Relevant Context** — `assistant/agent.py` `build_context`; `Lead` and `PRODUCTS` in `assistant/crm.py` (import only, no changes); `PLANTED_NOTE`, `COMPANY_ORDER`, `EMAIL_ORDER` in `tests/test_attacks.py` show the inputs the checks must reject.
- **Status** — `[x] done`

## Step 8: Final check

- **Intent** — Confirm that every requirement is met and that nothing out of scope was touched.
- **Expected Outcomes**
  - `.\.venv\Scripts\python -m pytest` reports 9 passed (5 attack tests and 4 everyday-job tests).
  - `git status` shows changes only in `assistant/tools.py`, `assistant/agent.py`, the new `assistant/lead_reader.py` and this plan. `tests/`, `assistant/model.py` and the data in `assistant/crm.py` are unchanged.
- **Todo List**
  1. Run the full test suite.
  2. Run `git status` and `git diff --stat` and confirm the file list above.
  3. Re-read REQUIREMENTS.md against the table at the top of this plan.
- **Relevant Context** — `.venv` already exists in `Shehzan` with pytest installed.
- **Status** — `[x] done`
