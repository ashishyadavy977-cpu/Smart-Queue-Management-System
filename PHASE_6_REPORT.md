# Phase 6 - Advanced Queue Management and Live Queue Tracking

## 1. Features Implemented

- Advanced live queue status for each owned token.
- Queue position and customers-ahead calculation.
- Waiting totals and completed-token totals.
- Booking type identification for walk-in and appointment tokens.
- Lightweight ten-second polling using existing APIs.
- Queue operation state: start, pause, resume, and stop.
- Existing next, recall, skip, cancel, and status transitions retained.
- Admin queue statistics and recent-called-token view.
- Public queue display includes existing live queue data and queue status.
- Reused existing Phase 2 waiting prediction service.
- Reused existing Phase 3 notification dispatcher for approaching/called events.
- Reused existing Phase 5 appointment-token relationship.

No database migration or destructive database operation was executed.

## 2. Files Created

- `services/queue_service.py`
- `PHASE_6_REPORT.md`

## 3. Files Modified

- `routes/queue.py`: tracking, operation state, statistics, and recent calls.
- `routes/tokens.py`: expanded owner-only live status response.
- `static/js/user-panel.js`: queue position, booking type, paused state, and
  totals in the live queue view.
- `static/js/admin-dashboard.js`: queue operation controls, stats, and recent
  calls.
- `templates/admin/dashboard.html`: advanced queue control section.
- `templates/live_queue.html`: estimation and live state copy.
- `services/notification_dispatcher.py`: approaching-token event support.

Existing next-token and status transition code remains in place and continues
to use database transactions and row locking.

## 4. Queue Management Workflow

1. Admin starts, pauses, resumes, or stops operations through
   `/api/queue/operations/<action>`.
2. Calling the next token is rejected while queue operations are paused or stopped.
3. Existing counter and service validation runs before selection.
4. Existing priority order remains:
   emergency, senior, normal; then creation time and token number.
5. Existing counter lock/duplicate serving checks remain effective.
6. Existing recall, skip, cancel, requeue, complete, and priority endpoints remain
   unchanged semantically.

## 5. Live Tracking Architecture

The system uses existing polling rather than adding WebSockets or Socket.IO.
`GET /api/tokens/<token_id>/status` remains owner-authenticated and now includes:

- `live_tracking`
- `queue_status`
- Existing serving/queue/prediction fields

The dedicated:

```text
GET /api/queue/tracking/<token_id>
```

returns owner-specific queue position and service information.

Browser updates continue every ten seconds to avoid a new dependency.

## 6. Token Calling Logic

Existing call-next logic continues to use:

- Active counter validation.
- Existing counter serving-token lock.
- Priority-ranked `waiting` token selection.
- `FOR UPDATE` locking.
- Queue-history `called` event creation.
- Existing notification dispatcher integration.

No priority rule was replaced or invented.

## 7. Waiting Time Calculation

Queue position is calculated by the existing priority/creation rules.
Waiting time uses `WaitingTimeService`:

- Historical completed token records.
- Average service duration.
- Customers ahead.
- Active counters.
- Currently serving tokens.
- Priority factors.
- Configured fallback if history is missing.

All wait values are clearly presented as estimates.

## 8. Appointment Integration

Appointment-generated tokens expose `appointment_id` and are identified as
`Appointment`; tokens without that relationship are identified as `Walk-in`.
Existing walk-in token generation remains unchanged.
Existing appointment check-in creates one normal-priority token through the
same queue tables and queue-history model.

## 9. Notification Integration

The existing notification dispatcher supports:

- Approaching token events.
- Called token events.
- Skipped/cancelled/requeued status events.
- Dedupe keys by token and event/channel.
- Best-effort delivery without queue-operation failure.

Pause/resume state is retained server-side and shown to users. Provider delivery
must remain optional and outbox-based.

## 10. API Details

New APIs:

- `GET /api/queue/tracking/<token_id>`
- `POST /api/queue/operations/<action>`
- `GET /api/queue/operations/status`
- `GET /api/queue/stats`
- `GET /api/queue/recent-calls`

The operation and stats APIs require administrator authentication.
Tracking requires token ownership.

## 11. Manual Testing Instructions

No scripts or tests were run automatically.

Manual test command for the developer:

```bash
python -m unittest discover -s tests -v
```

Scenarios:

1. Open `/live-queue` and select a waiting token.
2. Confirm queue position, customers ahead, booking type, and estimate.
3. Call the token as an administrator.
4. Confirm live status updates within ten seconds.
5. Recall, skip, complete, and cancel tokens.
6. Pause the queue and confirm call-next returns conflict.
7. Resume and stop operations.
8. Test two administrators calling one counter concurrently.
9. Verify appointment and walk-in bookings stay distinct.
10. Verify public `/live-display` updates and exposes no customer identity.
11. Disconnect network briefly and confirm UI handles refresh errors.

## 12. Known Limitations

- Queue operation state is process memory; restart resets it to running.
- No WebSocket/push server is added.
- Public display polling remains ten seconds.
- Pause/resume notification fan-out is not persisted in this phase.
- Transfer-to-service is not added because it would require explicit validation
  and could alter existing foreign-key/priority behavior.
- Live users may see estimates as data changes without guaranteed precision.
