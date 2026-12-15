# Everyday-life capability gaps

Thinking exercise (2026-12-15): what would a person actually use Thuon
for every week that it cannot do today? Grounded in the live registry
(159 caps). Thuon's centre of gravity is work-shaped: RFPs, fleet SSH,
content studios, connectors, research. Life-shaped jobs are mostly
absent — and Thuon's substrates (local-first single-user store,
notebook/KB, voice, vision, wearable events, schedulers, messaging
caps) fit life jobs unusually well, especially privacy-sensitive ones
(medical, family, money) where a cloud assistant is a hard sell.

## Per-domain gaps (exists → missing, capability-shaped)

### Trips
Exists: `travel_brief` (destination brief only), `calendar_tool`.
Missing:
- `trip_planner` — day-by-day itinerary from dates/destination/interests:
  routing, opening hours, pacing; writes calendar blocks + notebook.
- `trip_wallet` — harvest bookings (flights/hotels/trains) from Gmail/
  calendar into one itinerary document; disruption re-checks.
- `packing_list` — weather/activity/duration-driven checklist (travel_brief
  already fetches weather).
- `flight_price_watch` — route+dates price polling with alert thresholds.
- `trip_expenses` — receipt capture (extract_to_table substrate) split by
  traveller, settled totals.

### Shopping & household money
Exists: `finance_intelligence` (budget/portfolio over *supplied JSON* —
no ingestion), `extract_to_table`, `subscription_radar`.
Missing:
- `price_watch` — product URL/name → price history + drop alerts
  (web_fetcher + job_scheduler).
- `bank_feed_import` — statement PDF/CSV → categorized transactions
  feeding finance_intelligence (none exists; the JSON must be hand-made today).
- `bill_calendar` — due dates harvested from email/docs, reminder ladder.
- `receipt_vault` — warranties/returns: expiry + return-window alerts.
- `grocery_list` / `pantry` — photo of fridge/pantry → stock list and
  replenishment suggestions (vision captioning exists).

### Food
Nothing food-shaped. Missing:
- `recipe_vault` — save/normalize recipes from web/bookmarks into KB.
- `meal_planner` — week plan from dietary profile + recipes on hand →
  grocery list (pipeline into shopping).
- `fridge_expiry` — expiry tracking from receipt dates/photo labels.

### Meetings & communication rhythm
Exists: `zoom_meetings`, `meeting_notes_extractor`, `pre_meeting_brief`,
`email_reader/sender`, messaging caps.
Missing:
- `meeting_followthrough` — extracted action items chased automatically
  (owner nudges via messaging caps, overdue escalation into situation_picture).
- `scheduler_assistant` — propose times across calendars, timezone-fair.
- `recording_to_notes` one-shot glue (Zoom recording → Cohere transcribe →
  notes → tasks) — pieces exist, no single job.

### Home & living
Nothing home-shaped. Missing:
- `home_maintenance` — appliances, service dates, filter/battery schedules,
  contractor history; reminder ladder.
- `insurance_vault` — policies, renewals, claim evidence pack from KB.
- `local_services` — vetted tradespeople directory in KB (who fixed what,
  cost, satisfaction) → "who do we call for X" shell/phone lookup.
- `energy_dashboard` — utility bills parsed to usage/cost trend.

### Medical & health (local-first is the differentiator)
Nothing. Missing:
- `medication_schedule` — doses, refill dates, adherence log (wearable
  check-off), interaction notes from KB.
- `symptom_diary` — voice/wearable capture → dated timeline export for
  appointments; photo of rashes/labels via vision.
- `appointment_prep` — questions list from symptoms/history, records pack.
- `screening_radar` — vaccinations/screenings/renewals due dates.
- `lab_trends` — lab-result PDFs → longitudinal table (extract_to_table).

### People, relationships, social
Exists: work CRM only. Missing:
- `personal_crm` — people graph: birthdays, last contact, topics,
  how-you-know; fed by iMessage/email history (read locally).
- `occasion_radar` — birthdays/anniversaries + gift ideas per person
  (gift journal: ideas captured year-round, given/received log).
- `hosting_planner` — guest list, invites via existing messaging caps,
  RSVP tracking, menu from meal_planner.

### Exercise, habits, body
Exists: `wearable_events` (micro-interaction bus), `voice`.
Missing:
- `workout_planner` — weekly plan by goal/equipment/time; calendar blocks.
- `habit_tracker` — streaks/check-ins from wearable events + voice
  ("log a run"), weekly review into daily_brief.
- `nutrition_log` — meal photo → estimate + diary (vision exists).

### Study & learning
Exists (strong): notebook chat/flashcards/quiz/podcast/video, course_creator.
Missing:
- `spaced_repetition` — SM-2-style scheduling over notebook flashcards:
  due queue, grading (again/hard/good/easy), retention stats. Flashcards
  exist; the *schedule* — the part that makes them work — does not.
- `reading_queue` — read-later triage over bookmark_import (unread digest,
  "worth 20 minutes?" scoring, weekly reading podcast via notebook).
- `teach_back` — Feynman check: user explains a concept (voice/text),
  notebook grades gaps against sources.
- `language_tutor` — conversation practice with correction (voice cap).

### Work rhythm (smaller gaps in a strong area)
Exists: tasks, calendar, daily_brief, decision_log.
Missing:
- `inbox_triage` — priority sorting + draft replies over email_reader.
- `focus_blocks` — calendar timeboxing from task estimates/deadlines.
- `review_evidence` — performance-review pack from decision_log + runs.

### Family, kids, pets, identity
Nothing. Missing:
- `expiry_radar` — passports, licences, insurance, warranties, vehicle
  inspection — one deadline surface (subscription_radar pattern).
- `pet_care` — feeding/meds/vet schedules.
- `school_radar` — term dates, permission slips, activity kit lists
  (from email/docs).

## Cross-cutting enablers (build once, many caps consume)

1. **Reminder/deadline entity** — pipelines can schedule, but there is
   no first-class "remind me" object that surfaces in daily_brief /
   situation_picture. Reminders are the substrate for half the above.
2. **People graph** — shared by personal CRM, meetings, hosting, gifts,
   medical contacts. Today CRM is customer-shaped only.
3. **Location context** — current place/searched place feeds local
   services, restaurants, weather, trip legs. travel_brief has place
   APIs; nothing remembers *where the user is*.
4. **Household entity** — who lives here, dietary/allergy profile,
   vehicles, pets, policies: the static facts life caps key off.

## Build order (frequency × substrate readiness)

1. `expiry_radar` + reminder entity — pattern exists (subscription_radar),
   immediate anxiety payoff, cheap.
2. `spaced_repetition` — flashcards exist; small deterministic core,
   daily-use for anyone learning anything.
3. `personal_crm` + `occasion_radar` — iMessage/email already local.
4. `trip_planner` (+ packing, wallet) — travel_brief APIs exist.
5. `price_watch`, `bill_calendar`, `bank_feed_import` — money loop closure.
6. `medication_schedule` + `symptom_diary` — privacy story no cloud rival matches.
7. `meal_planner` → grocery list; `habit_tracker`/`workout_planner`.
8. `home_maintenance`, `insurance_vault`, `pet_care`, `school_radar`.
9. `language_tutor`, `teach_back`, `reading_queue`.
