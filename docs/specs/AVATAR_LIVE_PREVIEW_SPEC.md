# Spec: live Bitmoji avatar preview (demo only)

Hand this file to Claude Code. It describes what to build, what is known to work,
what is known NOT to work, and what must be verified before use.

## 1. Goal

A browser page where a hotel guest builds an avatar by choosing traits (face shape,
hair, hair colour, beard, beard colour, glasses, hat, skin colour). The avatar is a
Bitmoji image rendered by Bitmoji's unofficial preview server. The image must feel
"alive" through CSS motion. The guest's choices are saved as a list and later compared
exactly to identify the guest (identification logic is separate; see section 7).

This is for a hackathon demo only. It needs internet. It uses an unofficial,
undocumented Bitmoji endpoint that can break at any time. Keep the app's matching
logic independent of the images.

## 2. Facts established by testing

| Fact | Status |
|---|---|
| Preview URL renders a PNG when opened directly in a browser tab | WORKS |
| Changing `beard=2212` to `beard=-1` removes the beard (traits are controlled by numeric IDs in the URL) | WORKS |
| Embedding that URL in an `<img>` on our own page | DOES NOT WORK (image does not load; most likely Bitmoji blocks cross-origin embedding) |
| `referrerpolicy="no-referrer"` on the `<img>` | Did not fix embedding |
| Changing `rotation=0` to `rotation=1` (or other values) | DOES NOT WORK (no visible change; head cannot be turned) |
| Asset catalogue `https://api.bitmoji.com/avatar-builder-v3/assets` | Returns JSON with trait categories and numeric option IDs |
| Some option IDs from the catalogue | DO NOT RENDER or have no visible effect (exact ones unknown; must be validated, see section 5) |

Known-good URL (use as the base for every render):

```
https://preview.bitmoji.com/avatar-builder-v3/preview/head?scale=3&gender=1&style=5&rotation=0&beard=2212&brow=1555&cheek_details=1356&ear=1423&eye=1614
```

## 3. Architecture

```
Browser page  --->  local backend (same origin)  --->  preview.bitmoji.com
  /avatar?...         fetches PNG server-side,            returns PNG
  <img src=...>       caches it, returns it
```

- The page must NOT load images from preview.bitmoji.com directly. It loads
  `/avatar?<query>` from our own backend.
- The backend forwards the query string unchanged to
  `https://preview.bitmoji.com/avatar-builder-v3/preview/head?<query>`, sends a normal
  browser `User-Agent` header, and returns the PNG with `Content-Type: image/png`.
- Cache responses in memory keyed by the full query string (same query = same image).
- On upstream failure return HTTP 502 with a short text message; the page shows a
  friendly error and keeps the previous image.
- Implement the proxy as a route in the project's FastAPI backend (`GET /avatar`).
  A standalone stdlib version exists as `bitmoji_proxy.py` for reference.
  (NOTE 2026-12-04: `bitmoji_proxy.py` is NOT in this repo.)

## 4. URL building rules

1. Always start from the known-good base parameters:
   `scale=3, gender=1, style=5, rotation=0, beard=2212, brow=1555, cheek_details=1356, ear=1423, eye=1614`.
2. Override only the parameters the guest has changed.
3. Always send `rotation=0` (other values do nothing).
4. `-1` means "none" for optional traits (beard, glasses, hat).
5. Colour (`*_tone`) values are decimal RGB integers, e.g. `16764057`.
   Convert to hex for swatches: `'#' + n.toString(16).padStart(6, '0')`.
6. Keep `gender` and `style` fixed for the demo (1 and 5). Option IDs may be valid
   only for a specific gender/style combination.

## 5. Option IDs: candidate lists (MUST be validated before use)

Read from `traits.male.cm` in the asset catalogue by an automated tool. Some do not
work. Do not ship any ID that fails validation.

| URL parameter | Meaning | Candidate values |
|---|---|---|
| `face_proportion` | face shape | 1, 4, 7, 10, 13, 16 |
| `jaw` | jaw shape | 1388, 1389, 1390, 1391, 1392, 1393 |
| `hair` | hairstyle | 1305, 1328, 1302, 1330, 1346, 1723, 1711, 1306, 1721, 1722 |
| `beard` | beard | -1, 1343, 1344, 1345, 1628, 1629, 1630, 2276, 1636, 2212, 2321 |
| `glasses` | glasses | -1, 2900, 2901, 2841, 2842, 2853, 2854, 2855 |
| `hat` | hat / cap | -1, 2868, 2869, 2870, 2871, 2856, 2857, 2858 |
| `hair_tone` | hair colour | 2039326, 2566954, 3613466, 4795690, 5587258, 7164990, 6632737, 6700839 |
| `beard_tone` | beard colour | 0, 1579802, 3415562, 3218460, 3615014, 4271653, 5844766, 3875595 |
| `skin_tone` | skin colour | 9655597, 16764057, 11831872, 8080170, 9657655, 16691590, 13280865, 7355935 |

Note: the catalogue has no colour parameter for glasses or hats; offer differently
coloured glasses/hats as separate options instead. There is no scarf in the head render.

### Validation script (build this first)

Write `scripts/validate_bitmoji_ids.py` that, for every parameter and candidate value:

1. Builds the known-good base URL with only that one parameter changed.
2. Fetches it (through the same code path as the proxy).
3. Records: HTTP status, content type, image size, and SHA-256 of the bytes.
4. Compares the hash with the hash of the unchanged base image.
5. Classifies each value as:
   - `ok`: HTTP 200, image/png, hash differs from base (visible effect)
   - `no_effect`: HTTP 200 but identical to base (ignored by the server)
   - `error`: non-200 or not an image
6. Writes `results/bitmoji_ids.json` with only the `ok` values per parameter
   (plus `-1` for none where applicable, if `-1` itself renders).
7. Saves each `ok` image as a thumbnail in `results/thumbs/<param>_<value>.png`
   so the team can pick the best-looking 5 per category.

The page loads its option lists from `results/bitmoji_ids.json`, never from the
candidate table above.

## 6. Live preview animation (CSS only, on the flat image)

No real head turning, blinking or mouth movement is possible with this API. All motion
is applied to the image as a whole.

Structure (outer to inner): `.avbox` (300x300, `perspective: 600px`) > `.tilt` >
`.idle` > `.react` > two stacked `<img>` layers (A and B) for cross-fading.
Below the box, an elliptical `.shadow`.

| Effect | Element | Exact behaviour |
|---|---|---|
| Breathing | `.idle` | keyframes over 3.2 s, ease-in-out, infinite: 0%/100% `translateY(0) scale(1)`, 50% `translateY(-5px) scale(1.015)` |
| Sway | `.idle` | keyframes over 7 s, ease-in-out, infinite, `transform-origin: 50% 90%`: 0%/100% `rotate: 0deg`, 25% `-2deg`, 75% `2deg` |
| Shadow | `.shadow` | 140x14 px ellipse, `rgba(0,0,0,.12)`, 3.2 s in sync with breathing: 50% `scaleX(.9)`, opacity .8 |
| Follow pointer | `.tilt` | on `pointermove` over `.avbox`: x,y = pointer position normalised to -0.5..0.5; `transform: rotateY(x*18deg) rotateX(-y*12deg)`; `transition: transform .25s ease-out`; reset on `pointerleave` |
| Cross-fade | img A / B | load new URL into the hidden layer; on its `load` event set it to opacity 1 and the other to 0; `transition: opacity .35s ease` |
| Bounce on change | `.react` | after a new image loads: `.pop` 0.45 s `cubic-bezier(.3,1.6,.5,1)`: 0% `scale(.85,1.1)`, 60% `scale(1.06,.95)`, 100% `scale(1)` |
| Match reaction | `.react` | `.happy` 0.9 s: jumps of -40px (rotate -4deg) at 20% and -18px (rotate 3deg) at 55%, back to 0 at 40% and 70% |
| Confetti on match | inside `.avbox` | 40 small rectangles (8x12 px) in the 6 palette colours, each flies to a random offset (dx -150..150 px, dy -240..-20 px) while rotating 540deg and fading out over 1.1 s, then removed |
| Mismatch reaction | `.react` | `.shake` 0.6 s: rotate -7, 6, -5, 3, 0 deg at 20/40/60/80/100% |

Restart an animation class by removing it, forcing reflow (`void el.offsetWidth`),
and adding it again.

Do NOT implement: `rotation` parameter changes, "look around", "turn around".

## 7. Data and matching (unchanged by the visuals)

- Saved avatar = object of the secret keys only:
  `face_proportion, hair, hair_tone, beard, beard_tone, glasses, hat`
  (skin colour is not part of the secret).
- Matching = exact equality of that object (serialise with sorted keys).
- Images are never stored or compared.
- Menus show options in a shuffled order on every screen; values never change.

## 8. Acceptance checks

1. `GET /avatar?<known-good query>` returns HTTP 200 and a PNG.
2. The page shows the avatar inside the animated preview (not only in a new tab).
3. Every option offered in the menus is `ok` in `results/bitmoji_ids.json`.
4. Changing any menu updates the image with cross-fade and bounce.
5. Breathing, sway and pointer tilt run continuously and smoothly.
6. Save, change, rebuild identically, Check: match reaction + confetti.
   Rebuild differently, Check: shake.
7. With the network unplugged, the page shows a clear error and keeps working
   otherwise (no crash); the matching logic still works.

## 9. Known risks

- Unofficial endpoint: may change, rate-limit or block at any time.
- Needs internet during the demo; bring a hotspot.
- Sends the guest's avatar choices to an outside server, which conflicts with a
  privacy-first pitch. Keep an offline SVG avatar builder as a fallback behind a switch.
