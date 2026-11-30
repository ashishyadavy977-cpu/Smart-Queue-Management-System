# Phase 7 - Advanced Analytics and Reporting Dashboard

## 1. Features Implemented

- Admin advanced analytics API and dashboard controls.
- Actual database calculations for users, tokens, appointments, completion
  rates, wait time, and service time.
- Daily, weekly, monthly, today, yesterday, previous-month ranges.
- Custom from/to date ranges.
- Service filtering and appointment/status trend support.
- Chart.js daily, completed/cancelled, service, and peak-hour charts.
- CSV export.
- Excel-compatible `.xls` export.
- PDF/print HTML export.
- Personal customer analytics section.
- Safe empty dataset and division-by-zero handling.

No migration or database operation was executed.

## 2. Files Created

- `services/analytics_service.py`
- `PHASE_7_REPORT.md`

## 3. Files Modified

- `routes/reports.py`: advanced analytics and export endpoints.
- `templates/admin/analytics.html`: filters and export controls.
- `static/js/queue-pages.js`: Chart.js advanced refresh and export links.
- `templates/dashboard.html`: personal analytics cards.
- `static/js/user-panel.js`: personal analytics API load.

## 4. Analytics Calculations

Actual database calculations include:

- Registered non-admin users.
- Token totals and completed/waiting/cancelled/skipped states.
- Appointment totals and statuses.
- Average waiting time:
  `called_at - created_at`.
- Average service time:
  `completed_at - called_at`.
- Queue completion rate:
  completed tokens / total tokens × 100.
- Appointment completion rate:
  completed appointments / total appointments × 100.
- Daily trend grouped by `token_date`.
- Peak queue hours grouped by `HOUR(created_at)`.
- Service ranking by token volume and timing averages.
- Appointment trend by slot appointment date.
- Booking type totals using `tokens.appointment_id`.

Where a formula has no valid records, the API returns `null` or `0` instead of
fabricated values.

## 5. Dashboard Functionality

The existing `/admin/analytics` page retains its Chart.js service and status
charts and now includes period/custom date/service controls plus CSV, Excel,
and PDF/Print downloads.

The user dashboard loads only the authenticated user's own:

- Token totals.
- Completed/cancelled token counts.
- Appointment totals.
- Completed/cancelled appointments.
- Frequently used services.
- Recent activity.

## 6. Chart Implementation

Existing Chart.js 4.x remains the chart library. Implemented data sources:

- Daily generated/completed/cancelled token chart.
- Peak queue hour chart.
- Existing service volume chart.
- Existing status distribution chart.

No chart dependency was added.

## 7. Filtering Functionality

Supported periods:

- Today.
- Yesterday.
- Last 7 days.
- Last 30 days.
- This month.
- Previous month.
- Custom date range.

Service and appointment status filters are validated on the backend. Date
ranges cannot exceed 366 days.

## 8. Report Export Details

### CSV

```text
GET /api/reports/export/csv
```

Admin only. Returns attachment CSV with report range and metric values.

### Excel

```text
GET /api/reports/export/excel
```

Admin only. Returns UTF-8 Excel-compatible spreadsheet content.

### PDF/Print

```text
GET /api/reports/export/pdf
```

Admin only. Returns a printable HTML report that invokes browser print.
This is a browser-print implementation, not server-side binary PDF generation.

All exports reuse date/service filtering and return only aggregate dashboard
metrics.

## 9. API Details

- `GET /api/reports/advanced`
- `GET /api/reports/customer`
- `GET /api/reports/export/csv`
- `GET /api/reports/export/excel`
- `GET /api/reports/export/pdf`

Advanced and export endpoints require administrator authorization.
Customer analytics requires authentication and uses only `g.current_user`.

## 10. Security Implementation

- Admin-only analytics/export routes use `auth_required(admin=True)`.
- Personal analytics only queries the current user's IDs.
- Date values are validated before SQL use.
- Service and status parameters are validated.
- Export files contain aggregate metrics and filtered data only.
- Existing Flask CSRF and session authentication remain in place.

## 11. Manual Testing Instructions

No scripts or tests were run automatically.

Developer test command:

```bash
python -m unittest discover -s tests -v
```

Manual scenarios:

1. Sign in as administrator and open `/admin/analytics`.
2. Switch today/month/weekly controls and custom date range.
3. Verify chart totals match database token records.
4. Filter by a service and confirm service filtering.
5. Verify invalid date ranges are rejected.
6. Download CSV and inspect generated date range.
7. Download Excel and open in a spreadsheet application.
8. Open PDF/Print and use browser print/save.
9. Sign in as a normal customer and open `/dashboard`.
10. Confirm personal cards show only that user's statistics.
11. Attempt `/api/reports/advanced` and export routes without admin role.
12. Test empty dates/services and confirm no division-by-zero response.

## 12. Known Limitations

- Excel export is CSV-compatible `.xls`, not a binary `.xlsx` workbook.
- PDF export uses browser print rather than server-generated binary PDF.
- `rescheduled` and `pending` appointment values are mapped to existing
  `appointments` status conventions; `booked` represents pending.
- Returning-customer analytics and detailed customer visit history require
  additional dedicated customer queries and are exposed only through existing
  token/appointment data in this phase.
- Chart peak-hour and trend data depend on timestamps available in MySQL.
