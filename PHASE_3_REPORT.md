# Phase 3 - SMS and Email Notification System

## 1. Features Implemented

- SMTP email delivery through Python's standard `smtplib`.
- Provider-neutral SMS service with MSG91 and Twilio adapters.
- Notification preferences for email and SMS.
- Notification outbox and delivery-log integration.
- Deduplication keys for token and status events.
- Token generated, called, skipped, cancelled, and requeued event hooks.
- User notification preferences dashboard.
- Admin notification summary and recent activity dashboard.
- Safe best-effort delivery that does not block queue or token operations.

No database migration or destructive database operation was executed.

## 2. Files Created

- `services/email_service.py`
- `services/sms_service.py`
- `services/notification_templates.py`
- `services/notification_dispatcher.py`
- `services/notification_worker.py`
- `routes/notifications.py`
- `database/migrations/006_extend_notification_preferences.sql`
- `PHASE_3_REPORT.md`

## 3. Files Modified

- `services/notification_service.py`: concrete MySQL outbox, claiming, and logging.
- `routes/tokens.py`: token generated and customer-cancelled notification hooks.
- `routes/queue.py`: called and status-change notification hooks.
- `routes/admin.py`: notification summary/log API and manual processing endpoint.
- `routes/__init__.py`: module package remains valid.
- `app.py`: notifications blueprint registration.
- `config.py`: SMTP, MSG91, Twilio, and provider configuration.
- `.env.example`: required placeholders without credentials.
- `templates/dashboard.html`: notification preference controls.
- `templates/admin/dashboard.html`: notification management section.
- `static/js/user-panel.js`: preference load/save behavior.
- `static/js/admin-dashboard.js`: notification summary and activity loading.

## 4. Email Integration

`EmailService` supports SMTP host/port, optional SMTP authentication, STARTTLS,
plain text fallback, and HTML email content.

Email templates include:

- Customer name.
- Token number.
- Service name.
- Current token status.
- Estimated wait where supplied.
- Responsive HTML layout.

SMTP credentials are read only from environment variables and are never stored
in notification tables.

## 5. SMS Integration

The SMS service selects the configured adapter:

- `SMS_PROVIDER=msg91`
- `SMS_PROVIDER=twilio`

MSG91 and Twilio use their provider HTTP APIs. Credentials remain in environment
configuration.

SMS messages are short, event-specific, and use deduplicated outbox records.

## 6. Environment Configuration

Configure these placeholders in `.env.example` or the process environment:

```text
SMTP_HOST
SMTP_PORT
SMTP_USERNAME
SMTP_PASSWORD
SMTP_SENDER_EMAIL

SMS_PROVIDER
MSG91_AUTH_KEY
MSG91_SENDER_ID
MSG91_TEMPLATE_ID

TWILIO_ACCOUNT_SID
TWILIO_AUTH_TOKEN
TWILIO_PHONE_NUMBER
```

Do not commit real credentials.

## 7. Notification Event Integration

| Event | Outbox notification type | Deduplication scope |
|---|---|---|
| Token generated | `token` | token ID + generated + channel |
| Token called | `token` | token ID + called + channel |
| Token skipped/cancelled/requeued | `token` | token ID + status + channel |
| Customer token cancellation | `token` | token ID + cancelled + channel |

Outbox entries are created only after valid contact and preference checks.
Invalid email addresses and phone numbers are ignored.
Delivery provider exceptions are converted to outbox/log failures.

## 8. API Details

### User preferences

```text
GET /api/notifications/preferences
PATCH /api/notifications/preferences
```

PATCH body:

```json
{
  "email_enabled": true,
  "sms_enabled": false
}
```

Both endpoints require authentication and PATCH requires CSRF.

### Admin notification management

```text
GET /api/admin/notifications
POST /api/admin/notifications/process
```

Both require administrator authorization. Processing one pending outbox item
does not execute database migrations or modify queue state.

## 9. Testing Instructions

No tests or scripts were run automatically during implementation.

Suggested manual setup:

1. Configure SMTP or SMS provider environment variables.
2. Apply the existing notification migration only through the project's manual
   migration process.
3. Start the Flask application.
4. Sign in with a customer account.
5. Open `/dashboard`.
6. Enable email/SMS and save preferences.
7. Generate a token and verify the outbox/activity behavior.
8. Call, skip, requeue, or cancel the token as an administrator.
9. Confirm no duplicate notification is created for the same event/channel.
10. Open `/admin` and inspect the Notifications section.
11. Use `POST /api/admin/notifications/process` to process one pending item.

Suggested command for test execution by the developer:

```bash
python -m unittest discover -s tests -v
```

Tests should use mocked SMTP and SMS providers and a disposable MySQL database.

## 10. Known Limitations

- Appointment notification hooks require the future appointment workflow.
- SMS HTML templates are not used; SMS remains plain text.
- Provider delivery uses a manual/admin-triggered worker endpoint; no scheduled
  background worker is configured.
- Retry logic currently schedules failed items but does not guarantee an external
  scheduler will process them.
- Twilio and MSG91 HTTP responses are validated only at a basic level.
- Real provider credentials and network access are required for live delivery.
- Appointment booking/reminder workflows do not exist yet, so their dispatch
  calls can be added when those workflows are implemented.
