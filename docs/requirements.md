# Pilot requirements

Deliver a hosted, private tracker and assistant exclusively for university co-op and internship applications in ten working days. A fresh user must be able to finish the following journey without developer assistance.

| ID | Student need | Acceptance test |
| --- | --- | --- |
| R1 | Return to a private workspace | Register with email/password, confirm email if required, sign in and sign out. Refresh restores the session. Sign-out clears local views and protected requests without a valid token return 401. |
| R2 | Supply my résumé | See the processing disclosure, upload one text PDF, see pending then ready or actionable failure. Select it for a turn. Invalid files leave no rows. |
| R3 | Improve my résumé for a posting | Compare a pasted or saved job description with a fixture PDF. Separate required and preferred qualifications, cite a matching skill by filename and page, flag a gap in evidence and suggest a truthful bullet edit and skill-building action. Never invent experience or metrics. |
| R4 | Practice an interview | Request technical and behavioural practice separately for the same role. Each starts with one relevant question. After an answer, get specific feedback and one follow-up. Switching specialists ends practice. |
| R5 | Track applications | Create a record, reopen it from the list after refresh, update status and interview date, clear notes and delete. Verify all [tracker fields](api-contract.md#applications) round-trip without an AI call. |
| R6 | Manage my history | After refresh reopen an ordered thread with citations. Deleting a document removes it from future searches. Warn that chat text and source labels remain. Delete the thread and verify messages disappear. |
| R7 | Decide what to do next | Select several applications. Rank upcoming interviews and open deadlines by urgency, explain the ordering, flag expired opportunities and exclude closed ones. Changing a date changes the next recommendation. |
| R8 | Review one target end to end | Select one résumé and one application. See cited fit and edits, technical and behavioural prompts tied to findings, then a dated next action when dates exist. A failed stage leaves no partial turn or tracker edits. |

## Synthetic browser verification

The pre-hardening development workspace on `feat/multi-agent-orchestration` passed one controlled Chrome run with local Next.js and FastAPI, hosted Supabase, two confirmed synthetic accounts, one fictional PDF and two fictional applications. The run used four live OpenAI requests. The review returned in 6.737 seconds and rendered in 6.753 seconds. A page-two Python citation, hypothetical SQL question, dated checklist and four-node trace were verified. Five unauthorized operations, including a mixed-owner selection, returned 404 without provider calls. Sign-out cleared results and both accounts were empty after cleanup.

This run preceded the grounding and startup changes. Its temporary browser harness and screenshots are outside version control. It does not certify production, real student data handling or accuracy across other postings. Repeat controlled verification with approval against the intended deployment revision. Keep uploads closed until privacy, retention and isolation checks pass. Multi-turn feedback (R4), history (R6), multi-application ranking (R7), accessibility review and the hosted evaluation and performance targets below remain outstanding.

## Isolation gate

Default uploads to disabled on the server. Before accepting real files, run these checks with synthetic fixtures in the deployment environment. Use a controlled test deployment or restricted tester access for upload tests.

1. Verify expired, malformed and absent tokens fail. A disabled upload returns 403 for an authenticated caller. Verify normal operations for users A and B.
2. Seed unique markers for each user. As B, try A's IDs in lists, history, message creation, application detail and updates, mixed application and document selections, full reviews and all deletes. Expect filtered lists or 404, no changed rows and no marker in retrieval, citations or answers.
3. Exercise tracker policies via the Data API. Deny anonymous requests, forged owners and foreign rows. Verify authenticated users can manage their own entries. Keep document tables outside exposed schemas. Test owner isolation through the document RPCs as well as FastAPI. Chat remains planned.
4. Record results against the deployed revision. Any leak blocks release. Keep uploads closed until checks pass and the data-handling disclosure is approved.

## Quality and release

- Support keyboard navigation, visible focus, labeled inputs and readable mobile layouts at 360 px. Show empty, pending, retry and error states. Prevent duplicate sends while pending.
- Meet [request limits](api-contract.md). Target at least 18 of 20 hosted single-specialist turns completed within 20 seconds. Test five full reviews within the 30-second chat limit. Count failures as misses. Verify failed turns leave no partial history.
- Run the [AI evaluation](agents.md#evaluation) and R1–R8 on hosted HTTPS with fresh accounts. Require no unauthorized disclosures, fabricated citations or unhandled failures in this suite. Record timings, fixture results and deployment URL without personal data.

## Delivery plan

| Working days | Exit criterion |
| --- | --- |
| 1–2 | Both apps hosted, health check reachable, Supabase sessions and schema working |
| 3 | Two-account policy and authentication tests pass on synthetic records |
| 4–5 | Tracker CRUD, PDF ingestion, retrieval and cited career chat work on deployment with fixtures |
| 6–7 | Single-agent routing, interview practice, prioritization and reopened history pass |
| 8 | Full review, deletion, limits, failure recovery, mobile and keyboard checks pass |
| 9 | Full isolation gate, AI tests and performance run complete |
| 10 | Fix blockers, repeat failed checks and demonstrate hosted journey |

Defer scraping, job feeds, automated applications, streaming, Docker, advanced infrastructure, OCR, original downloads, voice, calendar integrations and automated reminders.
