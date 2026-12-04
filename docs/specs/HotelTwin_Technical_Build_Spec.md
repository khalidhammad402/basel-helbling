# Hotel Twin – Technical Build Spec (transcribed from HotelTwin_Technical_Build_Spec.pdf)

Build specification · Hack Apertus Basel 2026 · Helbling Identity Check.
Context document for an AI coding assistant. Technical content only.

**How to use this document:** Implement exactly what is described here. Where something is not
specified, do not invent it: keep it simple and mark it with a TODO comment. Section 14 lists what
is out of scope. Values marked (default) are implementation defaults the team may change; keep them
in one config file.

## 1. Goal

A hotel guest who returns without their key card or phone, when no staff are on duty, proves who
they are at a service robot in two layers:

1. **Layer 1 – find the guest:** the guest says or types first name and birth year. The system builds
   a key, e.g. `RANJ1998`, and looks up that one guest.
2. **Layer 2 – prove it:** the guest rebuilds the avatar ("twin") designed at check-in. An exact match
   shows the room number and issues a new card.

Everything doable by touch is also doable by voice. Apertus turns speech into the same actions the
buttons trigger. **Plain backend code validates every action and makes every access decision.**

## 2. Runtime setup for the hackathon

| Part | Implementation |
|---|---|
| Robot | Simulated by one web page in a laptop browser (touchscreen-friendly). Laptop mic + speaker stand in for the robot's |
| Frontend | One HTML/CSS/vanilla JS page; avatar drawn as layered SVG in the browser |
| Backend | Python, FastAPI, SQLite |
| Language model | Apertus v1.5 (8B) via an OpenAI-compatible chat-completions endpoint |
| Face-shape suggestion | MediaPipe Face Mesh in the browser + ratio rules; one frame, nothing stored |
| Booking system | Mock booking system inside the backend (seeded JSON); see §9 |
| Key card | Simulated "card issued" screen |
| Staff escalation | Simulated "Please wait for staff" screen + audit event |

### 2.1 Environment variables
- `LLM_NAME` – model name and version (Apertus v1.5)
- `LLM_BASE_URL` – base URL of the OpenAI-compatible endpoint
- `LLM_API_KEY` – API key for the endpoint

### 2.2 Voice input and output (default)
- Speech-to-text: browser Web Speech API (`SpeechRecognition`) where available; transcript sent to backend.
- A text input field is **always** shown as fallback for voice.
- Text-to-speech: browser `speechSynthesis` reads Apertus's `reply`.
- If Apertus is unreachable, the touch-only flow must still work completely.

## 3. Avatar model

A saved avatar is a list of choices (option IDs), never an image.

| Layer | Options | Counts in match |
|---|---|---|
| Face shape | oval, round, square, heart, diamond, long (6) | Yes |
| Skin tone | 6 tones; starts at a default | **No** |
| Hair | none, or 5 styles × 6 colours | Yes |
| Glasses | none, or 5 styles × 6 colours | Yes |
| Beard | none, or 5 styles × 6 colours | Yes |
| Headwear (cap) | none, or 5 styles × 6 colours | Yes |
| Scarf | none, or 5 styles × 6 colours | Yes |

### 3.1 Style and colour names (default)
| Layer | Styles (5) |
|---|---|
| Hair | short, long, curly, bun, mohawk |
| Glasses | round, square, wide, aviator, half_rim |
| Beard | full, goatee, moustache, chin_strap, stubble |
| Headwear | baseball_cap, beanie, cowboy_hat, top_hat, beret |
| Scarf | wrap, long, knot, bandana, striped |
| Colours (6, shared) | black, brown, blonde, red, blue, green |
| Skin tones (6) | skin_1 … skin_6 (light to dark) |

### 3.2 Data shape
```json
{
  "face": "round",
  "skin": "skin_3",
  "hair":    {"style": "short", "colour": "black"},
  "glasses": {"style": "round", "colour": "blue"},
  "beard":   null,
  "cap":     {"style": "cowboy_hat", "colour": "brown"},
  "scarf":   {"style": "bandana", "colour": "green"}
}
```

### 3.3 Matching rule
- Canonical form = face + for each of hair, glasses, beard, cap, scarf: `style:colour` or `none`.
- **Skin tone is ignored.** A layer set to null/none has no colour.
- Match = canonical forms exactly equal. No partial or fuzzy matching.

### 3.4 Builder UI rules
- Every layer has a style selector (incl. "none") and a colour selector; colour selector disabled when style is "none".
- Live preview updates on every change.
- Undo, redo and reset are available as buttons.
- **Lockout screen only:** order of options in every selector is reshuffled on every attempt. Icons and colours themselves never change.
- At check-in, show the hint: "Add at least two items that don't look like you."

## 4. Layer 1 key
| Rule | Example |
|---|---|
| Remove accents, keep only letters A–Z, uppercase | Jürg → JURG |
| Take the first 4 letters; if shorter, take all letters | Ranjith → RANJ · Li → LI |
| Append the 4-digit birth year | RANJ + 1998 → RANJ1998 |
| Birth year must be between 1900 and the current year | — |

The key is stored as plain text (no hashing).

## 5. Flows

### 5.1 Check-in and enrolment
| # | Step | Guest | Frontend / Apertus | Backend |
|---|---|---|---|---|
| 1 | Start | Taps "Create my Hotel Twin" or says it | Greets in the guest's language | — |
| 2 | Verify booking | Enters or says room number + enrolment code | Apertus converts spoken numbers to digits | Checks mock booking: active booking for this room and unused, unexpired code. Else: "Please ask staff" |
| 3 | Pick guest | Taps or says own name if several guests share the room | Shows names as "Ranjith G." | Returns guests of that booking; on selection builds the key from booking data |
| 4 | Face suggestion | Allows camera or skips | One frame → MediaPipe → face shape; no camera: random shape | — |
| 5 | Build twin | Edits by touch or voice | Apertus returns actions; preview updates | Validates every action |
| 6 | Save | "Save it" | Confirms aloud | Uniqueness check (5.4). Stores guest record; marks enrolment code used |

### 5.2 Lockout recovery
| # | Step | Guest | Frontend / Apertus | Backend |
|---|---|---|---|---|
| 1 | Start | "I forgot my card" | Asks for first name + birth year | If robot-wide limit reached → staff screen |
| 2 | Layer 1 | Says "Ranjith, 1998" or types it | Apertus returns `set_key` action | Looks up key. **Unknown keys continue to step 3 and fail exactly like a wrong twin** |
| 3 | Layer 2 | Rebuilds the twin by touch or voice | Reshuffled options; Apertus returns actions | — |
| 4 | Check | Says "check my twin" or taps | — | Exact match against **that key's guest only**; booking still active? |
| 5 | Granted | — | Shows room number + "Card issued" | Logs event; resets that key's try counter |
| 6 | Not granted | Tries again | Never says which item was wrong | After 3 failures per key, or 5 per rolling hour on the robot → staff screen |

### 5.3 Checkout
- Mock booking endpoint `POST /api/pms/checkout` deletes all guest records for that booking.
- A periodic job (on backend start and every hour) deletes guest records whose `expires_at` has passed.

### 5.4 Uniqueness at check-in
- If another stored guest has the **same key** and an identical canonical avatar, reply "This twin is already taken, please change one item."
- Never compare against guests with a different key, so the reply never reveals other guests.

## 6. Voice control with Apertus

**Rule: every screen action has a voice equivalent.** Apertus never draws or stores the avatar; it
returns actions that the frontend applies exactly like button taps, after backend validation.

### 6.1 Action set
| Action | Parameters | Allowed on screens | Example utterance |
|---|---|---|---|
| set_face | value | builder | "Make my face rounder" |
| set_skin | value or "lighter"/"darker" | builder | "A bit darker skin" |
| set_style | layer, value | builder | "Give me a bun" |
| set_colour | layer, value | builder | "Blue glasses" |
| remove | layer | builder | "No beard" |
| undo / redo | — | builder | "Undo that" |
| reset_draft | — | builder | "Start again" |
| randomise | layers (optional) | builder, **check-in only** | "Pick something fun" |
| describe_draft | — | builder | "What does my twin look like now?" |
| save | — | check-in builder | "Save it" |
| check_twin | — | lockout builder | "Check my twin" |
| next / back / cancel | — | all | "Next" |
| help | — | all | "What can I change?" |
| set_language | de \| fr \| it \| en | all | "Parlez-vous français?" |
| set_room | digits | check-in | "Room two-one-four" |
| set_code | string | check-in | "Code A7 K9" |
| select_guest | index | check-in | "I'm Priya" |
| set_key | first_name, birth_year | lockout | "Ranjith, neunzehnhundertachtundneunzig" |

Several actions may be returned for one utterance ("round glasses, green scarf, no hat" → 3 actions).

### 6.2 Request to Apertus
Backend calls `{LLM_BASE_URL}/chat/completions` with:
- System prompt: role, full action set, the **public option list** (all IDs from §3), current screen name, guest's language, instruction to answer with JSON only.
- User message: the transcript, plus the **current draft** shown on screen.

**Apertus never receives:** stored avatars, room numbers, booking data, other guests, try counters, or whether a key exists.

### 6.3 Required response format
```json
{
  "actions": [
    {"type": "set_colour", "layer": "cap", "value": "red"},
    {"type": "remove", "layer": "beard"}
  ],
  "reply": "Done: red cap, no beard. Anything else?",
  "clarify": null,
  "confidence": 0.94
}
```
If unsure, Apertus returns no actions and a clarify object, e.g.
`{"question": "Navy or royal blue?", "options": ["blue", "black"]}`.

### 6.4 Backend validation
1. Parse JSON; if invalid, retry once, then reply "Sorry, please try again or use the screen."
2. Drop any action whose type is not allowed on the current screen.
3. Drop any action whose layer or value is not in the option list.
4. Return only valid actions + reply to the frontend.
5. **Confidence thresholds (default):** ≥ 0.85 apply; 0.5–0.85 ask the clarify question; < 0.5 ask the guest to use the screen.

### 6.5 Apertus boundaries
| Apertus can | Apertus cannot |
|---|---|
| Edit and describe the draft on screen | See or describe the saved twin |
| Fill room, code, guest choice and key from speech | Look up bookings, rooms or guests |
| Trigger save and check_twin | Decide a match, grant access or issue a card |
| — | Say which item in a rebuild was wrong |

## 7. Face-shape suggestion
- Browser takes one camera frame; MediaPipe Face Mesh returns landmarks.
- Ratio rules (face length/width, jaw width/forehead width) map to one of the 6 shapes; thresholds in config.
- Frame and landmarks discarded immediately; nothing sent to backend except the chosen shape ID.
- No camera or permission denied → random face shape.
- Optional experiment: send the same frame to Apertus for classification and log agreement with the rules. Must be switchable off and must not block the flow.

## 8. Data model (SQLite)
| Table | Columns |
|---|---|
| guests | id, booking_id, room, first_name, birth_year, key, avatar_json, expires_at, created_at |
| lockout_tries | key, failed_count, last_failed_at |
| robot_failures | id, failed_at (rolling 1-hour limit) |
| audit_events | id, type, room (nullable), created_at (types: enrolled, granted, failed, staff_escalation, deleted) |
| bookings (mock) | id, room, checkin_date, checkout_date, status |
| booking_guests (mock) | id, booking_id, first_name, last_name, birth_date |
| enrolment_codes (mock) | code, booking_id, expires_at, used |

**Never stored:** photos, camera frames, face landmarks, audio, transcripts, Apertus conversations.

## 9. Mock booking system
- Seed from `src/backend/seed.json` on first start.
- At least 3 bookings, one with 2 guests sharing a room, e.g. room 214: Ranjith G. (1998) and Priya G. (2000); room 305: Jürg M. (1985); room 112: Li W. (1990).
- Enrolment codes: 6 characters, single use, valid 24 hours.
- Endpoints kept behind one Python interface (`BookingProvider`) so a real booking system can replace the mock later.

## 10. Backend API
| Method + path | Body | Response |
|---|---|---|
| GET /api/options | — | Full option list (§3) |
| POST /api/enrol/start | {room, code} | {session_id, guests:[{guest_index, display_name}]} or {error:"ask_staff"} |
| POST /api/enrol/select | {session_id, guest_index} | {ok:true} |
| POST /api/enrol/save | {session_id, avatar} | {ok:true} or {error:"already_taken"} |
| POST /api/lockout/start | {first_name, birth_year} | {session_id} (always, also for unknown keys) or {result:"staff"} |
| POST /api/lockout/verify | {session_id, avatar} | {result:"granted", room} \| {result:"retry"} \| {result:"staff"} |
| POST /api/voice | {transcript, screen, draft, language} | {actions, reply, clarify} |
| POST /api/pms/checkout | {booking_id} | {deleted:n} |
| POST /api/admin/reset | — | Reseed database (demo only) |

Responses for unknown keys and wrong avatars must be identical in content and similar in timing.

## 11. Security controls (must implement)
1. Enrolment only with a valid room + unused, unexpired enrolment code.
2. Same response for unknown and known keys.
3. 3 failed rebuilds per key → that key gets "staff" until reset by a successful staff action or `/api/admin/reset`.
4. 5 failed rebuilds per rolling hour across the robot → every lockout returns "staff" until the window passes.
5. Lockout match compares against the guest with that key only.
6. Booking must still be active at the moment of granting.
7. Apertus output is never trusted: every action validated; Apertus has no endpoint that grants access.
8. Guest records deleted at checkout and by the expiry job.

## 12. Repository structure
Use the Hack Apertus template. **Do not rename or move** README.md, technical_report.md,
challenge_description.md or LICENSE. All code goes in `src/`.
```
README.md               (template, unchanged)
technical_report.md     (team fills in)
challenge_description.md (template, unchanged)
LICENSE
src/
  frontend/  index.html, app.js, avatar.js (SVG layers), voice.js, faceshape.js, styles.css
  backend/   main.py (FastAPI), db.py, matching.py, keys.py, limits.py,
             booking_provider.py, apertus.py, prompts.py, config.py, seed.json
  tests/     test_keys.py, test_matching.py, test_limits.py, test_voice_validation.py
  requirements.txt
  run.sh     (one command: install, seed, start backend, serve frontend)
```

## 13. Acceptance tests
| # | Test | Expected |
|---|---|---|
| T1 | Key building: Ranjith 1998, Jürg 1985, Li 1990 | RANJ1998, JURG1985, LI1990 |
| T2 | Same avatar with different skin tone | Match |
| T3 | One accessory colour different | No match |
| T4 | Unknown key + any avatar | Same "retry" response as wrong avatar; "staff" after 3 |
| T5 | 3 wrong rebuilds for one key | "staff" for that key |
| T6 | 5 wrong rebuilds across different keys within 1 hour | "staff" for every lockout |
| T7 | Enrolment code reused | "ask_staff" |
| T8 | Voice: "red cap and no beard" on builder | 2 valid actions applied |
| T9 | Voice: unknown value, e.g. "purple scarf" | Action dropped; guest asked again |
| T10 | Voice: "set_key" sent while on builder screen | Action dropped |
| T11 | Checkout of booking 214 | Both guests of room 214 deleted |
| T12 | Apertus endpoint offline | Touch-only check-in and lockout still work |
| T13 | Lockout options order | Different order on each attempt |

## 14. Out of scope for the hackathon
- Real temi robot app or temi SDK integration.
- Real booking-system (PMS) connector; use the mock.
- Real key-card encoder or lock integration; use the simulated screen.
- Real video call to staff; use the simulated screen.
- User accounts, admin dashboard, multi-hotel support, payments.
- Storing or sending photos, audio or face data anywhere.
- Any feature not described in this document.
