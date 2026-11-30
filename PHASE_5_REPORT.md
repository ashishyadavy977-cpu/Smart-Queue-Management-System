# Phase 5 - Advance Appointment Booking System

## 1. Features Implemented

- Authenticated appointment booking for active services.
- Date and service slot selection.
- Past, started, duplicate, and fully booked slot prevention.
- Transactional slot locking and capacity checks.
- Appointment booking, cancellation, rescheduling, and history.
- Existing database statuses:
  `booked`, `confirmed`, `checked_in`, `completed`, `cancelled`, `no_show`.
- Admin appointment search, filters, status updates, statistics, and slots.
- Appointment check-in to one normal-priority existing queue token.
- Duplicate appointment token prevention.
- Best-effort Phase 3 notification hooks for booking, cancellation,
  rescheduling, and confirmation.

No migration or destructive database operation was executed.

## 2. Files Created

- `routes/appointments.py`
- `templates/appointments.html`
- `PHASE_5_REPORT.md`

## 3. Files Modified

- `services/appointment_service.py`: concrete slot reservation, capacity,
  cancellation, rescheduling, available slots, and history functions.
- `app.py`: appointments blueprint registration.
- `routes/pages.py`: `/appointments` user page route.
- `templates/base.html`: appointments navigation link.
- `static/js/user-panel.js`: slot loading, booking, history, cancel, and UI.
- `templates/admin/dashboard.html`: appointment management and slot creation UI.
- `static/js/admin-dashboard.js`: appointment loading, filters, actions,
  daily statistics, and slot creation.
- `services/notification_dispatcher.py`: appointment notification helper.

## 4. Booking Workflow

1. Registered user opens `/appointments`.
2. User selects an active service and future date.
3. User selects an available slot.
4. Backend rechecks service and slot validity.
5. A transaction locks the slot and counts active appointments.
6. Capacity and duplicate checks complete before insert.
7. Booking reference and appointment are returned.
8. Notification is enqueued only as a best-effort operation.

## 5. Time Slot Management

Slot records use `appointment_time_slots`:

- Service.
- Appointment date.
- Start/end time.
- Capacity.
- Active state.

The system hides full and past/started slots. Slot creation rejects overlapping
time ranges for the same service/date. Concurrent booking is protected by row
locking and revalidation inside one transaction.

## 6. API Details

### User APIs

- `GET /api/appointments/slots`
- `POST /api/appointments`
- `GET /api/appointments`
- `PATCH /api/appointments/<id>/cancel`
- `PATCH /api/appointments/<id>/reschedule`
- `POST /api/appointments/<id>/check-in`

### Admin APIs

- `GET /api/appointments/admin`
- `GET /api/appointments/admin/stats`
- `PATCH /api/appointments/admin/<id>/status`
- `GET /api/appointments/admin/slots`
- `POST /api/appointments/admin/slots`
- `PATCH /api/appointments/admin/slots/<slot_id>`

All APIs follow existing authentication and CSRF rules.

## 7. Appointment and Token Integration

Check-in creates a normal-priority waiting token using the existing
`tokens` allocation and queue-history pattern. `appointment_id` on the token
creates an explicit relationship and the existing uniqueness prevents duplicate
active tokens for one appointment. Walk-in token generation remains unchanged.

## 8. Notification Integration

Booking, rescheduling, cancellation, and confirmation events use the existing
notification dispatcher/outbox where preferences allow it. Notification failures
do not cancel or roll back the appointment.

## 9. Testing Instructions

No scripts or tests were run automatically.

Manual test command:

```bash
python -m unittest discover -s tests -v
```

Manual scenarios:

1. Sign in and open `/appointments`.
2. Select service/date/slot and book successfully.
3. Confirm a reference and booking status.
4. Attempt a second active booking in the same slot.
5. Try a past date or started slot.
6. Fill capacity and confirm the slot disappears.
7. Cancel and reschedule an appointment.
8. Check in on the appointment date.
9. Confirm only one token is generated.
10. Use `/admin` to filter/search/manage appointment statuses.
11. Create and update slot configurations.
12. Verify unauthorized users cannot view or modify another user's appointment.
13. Verify notification failure does not fail booking.

## 10. Known Limitations

- Appointment reminders require a separate scheduler/worker in a later phase.
- Slot duration generation is configurable only by administrator-created slots;
  no recurring slot-generation background job was added.
- Status `rescheduled` is not a value in the existing database enum. The system
  preserves the existing enum and rescheduling by updating slot/service fields
  while keeping an active existing status.
- `pending` is also not in the existing enum; `booked` is used as its
  backward-compatible pending state.
- Real concurrent booking requires the migration and MySQL schema to be
  initialized in the test environment.
