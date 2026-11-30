# Phase 4 - Voice Announcement System

## 1. Features Implemented

- Browser-native Web Speech API announcement support.
- English and Hindi language selection.
- Configurable speech rate and volume.
- Optional customer-name inclusion setting.
- Queue-style announcement handling to prevent overlap.
- Enable Sound and Mute/Unmute controls.
- Session-based repeated-event suppression.
- Live queue announcement history based on `queue_history`.
- Admin voice settings and test announcement controls.
- Browser unsupported and speech-error handling.

No database migration or duplicate queue-history event was added.

## 2. Files Created

- `PHASE_4_REPORT.md`

No separate announcement database table or paid TTS package was required.

## 3. Files Modified

- `app.py`: in-memory default voice settings initialized for the app process.
- `routes/queue.py`: voice settings and queue-history announcement event APIs.
- `templates/live_queue_display.html`: enable sound, mute, current announcement,
  and announcement history UI.
- `static/js/queue-pages.js`: polling integration, browser speech synthesis,
  language/voice selection, overlap queue, mute, and page-refresh deduplication.
- `templates/admin/dashboard.html`: voice settings section and navigation link.
- `static/js/admin-dashboard.js`: settings load/save and test voice control.
- `static/css/user-panel.css`: live voice indicator styling.

## 4. Voice Technology Used

The implementation uses the browser's:

- `window.speechSynthesis`
- `SpeechSynthesisUtterance`
- Browser-provided language voices

No external paid voice provider is used. Pronunciation depends on the browser
and operating system voice inventory.

## 5. Language Support

- English: `en-IN`
- Hindi: `hi-IN`

The browser chooses the best matching installed voice. If no matching voice
exists, it falls back to another available browser voice.

## 6. Admin Settings

Administrators can configure:

- Voice enabled/disabled.
- English or Hindi language.
- Speech speed from 0.5 to 2.0.
- Volume from 0 to 1.
- Whether the customer name is included.
- Test voice playback.

Settings endpoints:

```text
GET /api/queue/voice/settings
PATCH /api/queue/voice/settings
```

Both are admin-authorized. Settings are application-process memory in this
phase and require no database migration.

## 7. Live Announcement Workflow

1. A token is called and an existing `queue_history` row is created with
   `event_type = 'called'`.
2. `/live-queue` polls `/api/queue/display` every ten seconds.
3. `/api/queue/voice/events?limit=10` reads recent `called` queue history rows.
4. The display calculates a stable announcement event ID.
5. `sessionStorage` prevents old events from being announced again after refresh.
6. SpeechSynthesisUtterance events are serialized through a queue.
7. Multiple calls play consecutively instead of overlapping.

Example English text:

```text
Token number 102, please proceed to Counter 2.
```

Example Hindi text:

```text
टोकन संख्या 102, कृपया Counter 2 पर जाएँ।
```

## 8. Announcement History

Recent announcements are read from:

- `queue_history`
- `tokens`
- `services`
- `counters`

The live display shows token number, counter, time, and announced status.
It does not insert duplicate queue-history records.

## 9. Testing Instructions

No scripts or test suite were run automatically.

Manual scenarios:

1. Open `/live-display` and select an Enable Sound button if shown.
2. In `/admin`, open Voice settings.
3. Enable voice and select English.
4. Save settings and run Test voice.
5. Call a waiting token from Queue control.
6. Verify token number and counter are announced on the live display.
7. Call multiple tokens consecutively and confirm queue serialization.
8. Select Hindi and verify an available Hindi voice.
9. Mute/unmute the live display.
10. Disable voice and call another token; confirm no speech occurs.
11. Refresh `/live-display`; confirm old calls do not repeat.
12. Open the page in a browser without Web Speech support; confirm the UI remains
    usable and shows unsupported status.
13. Disconnect or interrupt network polling; confirm the queue display reports
    refresh failure while existing queue controls continue to function.

Developer test command for manual execution:

```bash
python -m unittest discover -s tests -v
```

## 10. Known Limitations

- Browser autoplay restrictions require a visible Enable Sound interaction.
- Voice selection depends on installed browser/OS voices.
- Hindi may fall back to another voice if no Hindi voice is available.
- In-memory settings reset when the Flask process restarts.
- sessionStorage deduplication is per browser tab/session, not server-wide.
- Refreshing after a server restart can re-read recent history; existing events
  are still deduplicated only while a session storage key remains.
- No network WebSocket or push transport is used; existing ten-second polling
  is the event source.
- Customer names are intentionally not read by default and were not exposed in
  public voice events.
