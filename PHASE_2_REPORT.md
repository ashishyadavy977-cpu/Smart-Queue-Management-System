# Phase 2 - AI Waiting Time Prediction

## 1. Implemented Features

- Statistical waiting-time prediction using existing `tokens` records.
- Historical average and median calculations for completed service activity.
- Priority adjustment for normal, senior, and emergency tokens.
- Active-counter capacity and current serving-token consideration.
- Fallback estimate when completed historical records are insufficient.
- Safe unavailable-state handling for no active counters or invalid data.
- Owner-authenticated JSON prediction API.
- Prediction display in the live queue and user dashboard.
- Prediction overview and actual-versus-predicted statistics in the admin
  dashboard.

No database migration or destructive database operation was created or executed.

## 2. Prediction Methodology

The initial implementation is statistical and does not require a machine-learning
dependency.

Historical data uses the last 30 days of completed token records:

- `created_at` for queue arrival.
- `called_at` for the beginning of service.
- `completed_at` for service completion.
- `service_id` for service-specific results.
- `counter_id` for current counter activity.
- `priority_type` for priority adjustments.
- `status` for completed, cancelled, skipped, and terminal handling.

For waiting tokens:

1. Count customers ahead using the existing priority and creation order.
2. Count active counters for the token's service.
3. Calculate average service duration from valid completed records.
4. Calculate median and average historical wait where available.
5. Reduce remaining time for currently serving tokens.
6. Divide expected work across active counters.
7. Apply an estimate factor:
   - Emergency: 0.75
   - Senior: 0.85
   - Normal: 1.00
8. Round upward to whole minutes and never return a negative value.

When no completed history exists, the configured fallback uses
`PREDICTION_FALLBACK_MINUTES_PER_CUSTOMER`, defaulting to 5 minutes per customer.
With no active counters, the API returns `null` wait and call-time values.
ML support can be added only after sufficient real historical data and validation
become available.

## 3. Files Created

- `services/waiting_time_service.py` was updated from a Phase 1 architecture
  interface into an implementation/data-access service.
- `PHASE_2_REPORT.md`

No new database migration or new prediction table was added.

## 4. Files Modified

- `services/waiting_time_service.py`: statistical prediction, feature validation,
  fallback logic, terminal states, and service overview.
- `routes/queue.py`: owner-authenticated prediction endpoint.
- `routes/tokens.py`: prediction added to live token status response.
- `routes/admin.py`: service-level prediction overview endpoint.
- `config.py`: application timezone and fallback prediction settings.
- `.env.example`: non-secret prediction/timezone placeholders.
- `templates/dashboard.html`: user dashboard prediction card.
- `templates/live_queue.html`: prediction-oriented estimate note.
- `templates/admin/dashboard.html`: prediction overview table.
- `static/js/user-panel.js`: user/live prediction display and polling integration.
- `static/js/admin-dashboard.js`: admin prediction overview and actual wait
  comparison loading.
- `tests/test_phase1_architecture.py`: prediction unit coverage.

## 5. API Details

### Token prediction

```text
GET /api/queue/prediction/<token_id>
```

- Requires authentication.
- Returns only a token owned by the current user.
- Invalid or unauthorized token IDs return HTTP 404.
- CSRF is not required for this read-only endpoint.

Example response fields:

```json
{
  "token_id": 42,
  "service_id": 3,
  "estimated_wait_minutes": 12,
  "estimated_call_time": "2026-11-30T12:12:00+00:00",
  "customers_ahead": 4,
  "active_counters": 2,
  "confidence_level": "medium",
  "prediction_method": "statistical_history",
  "last_updated": "2026-11-30T12:00:00+00:00"
}
```

Terminal token states return a zero wait and `terminal_state` method.
Cancelled tokens do not expose queue-position estimates.

### Admin prediction overview

```text
GET /api/admin/predictions
```

- Requires administrator authentication.
- Returns each active service's waiting count, active counter count,
  average predicted wait, and average actual wait.

### Existing live status integration

The existing `GET /api/tokens/<token_id>/status` response includes a
`prediction` object alongside the existing estimated wait field, preserving
backward compatibility.

## 6. Test Results

Tests were not executed because this implementation pass followed the
working rule that prohibits terminal commands and automatic test execution.

Prediction test coverage added in `tests/test_phase1_architecture.py` includes:

- Empty queue.
- Single waiting token.
- Multiple waiting tokens.
- Multiple active counters.
- No active counters.
- Senior priority.
- Emergency priority.
- Insufficient historical data.
- Completed and cancelled tokens.
- Invalid prediction feature inputs.

The existing suite should be run manually from the project root:

```bash
python -m unittest discover -s tests -v
```

No migration or destructive database command was run during implementation.

## 7. UI Verification Instructions

1. Start the Flask application using the project's existing environment setup.
2. Register or sign in as a customer.
3. Open `/dashboard`.
4. Confirm an active waiting or serving token displays the prediction card.
5. Open `/live-queue`.
6. Select a token and confirm the details show wait, expected call time,
   customers ahead, confidence, and last-updated time.
7. Wait for the existing ten-second live refresh or change queue status.
8. Sign in as an administrator.
9. Open `/admin` and locate the **Prediction overview** table.
10. Confirm waiting count, active counters, predicted average, and actual average
    are present for active services.

Use browser developer tools to inspect:

- `GET /api/queue/prediction/<token_id>`
- `GET /api/tokens/<token_id>/status`
- `GET /api/admin/predictions`

## 8. Known Limitations

- No ML model is trained until sufficient real historical data exists.
- Predictions use the existing statistical fallback and should be presented as
  estimates, not guarantees.
- Accuracy depends on complete `called_at` and `completed_at` values.
- Skipped, cancelled, and historically incomplete records are handled safely
  but are not treated as normal completed service samples.
- No prediction snapshot table was added, so actual-versus-predicted data is
  calculated directly from current completed-token history.
- Browser timezone formatting depends on the browser and application timezone
  setting.
- Queue predictions refresh through existing polling and are not pushed through
  WebSockets.
