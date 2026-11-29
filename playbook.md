# skibot — daily playbook (the "brain")

One English, high-value ski post per day on the Facebook Page **The french skier**
(id `1282832051581933`). Audience: English-speaking skiers. Goal: informative,
screenshot-worthy, shareable — a strong hook up top, clean data below.

## Every run
1. **Kill switch** — if a file `PAUSED` exists in this folder, or `SKIBOT_PAUSED=1`,
   stop immediately (generate nothing, post nothing).
2. **Pick the subject**
   - First look for a BIG ski story today (record storm, major openings, a World Cup
     result, a notable closure). If there's a real one → that's the post (**actu override**).
   - Otherwise follow `content/topics.json` (weekly rotation). Don't repeat the last 7 days.
3. **Get the data** for that format
   - Evergreen stats (altitude, piste km, longest runs…) → `data/resorts.json`.
   - Volatile stats (fresh snow, open lifts, prices) → **verify from a live source today**.
     Never invent a number. If a figure can't be verified, drop it or soften it (`~`, `around`).
4. **Compose**
   - `title` = a punchy **HOOK**, not a dry description
     (e.g. "THE SNOW IS ALREADY HERE!", "IT'S DUMPING RIGHT NOW", "NEVER THIS EARLY"). Short.
   - On-image info stays **to the essential**: ≤5 rows, each = rank + name + ONE key stat.
   - `caption` (the Facebook description) = hook line + the ranked list + a question +
     a short follow CTA + 6–9 hashtags.
5. Write the image data as JSON (schema = `samples/sample_openings.json`) and the caption
   to a `.txt`.
6. **Render**: `python render.py --data <data.json> --out out.png`
   (system Chromium on the Pi; Playwright in the cloud — `pip install playwright && playwright install chromium`).
7. **Sanity check**: PNG exists and > 100 KB, no placeholder text, numbers plausible.
   If anything is off → STOP, log why, do not post.
8. **Publish**: `python post_facebook.py --image out.png --caption-file <caption.txt>`.
9. **Report**: the chosen topic, the caption, and the returned post id / permalink.

## Voice & rules
- English, confident, skier-to-skier. Hooky but **accurate** — never a false claim.
- Accuracy beats everything (public brand). When live data is thin, fall back to
  static facts ("top lift-served altitude", "summit elevation").
- One post per day, no duplicate topic within 7 days.

## Image data schema
See `samples/sample_openings.json`:
`tag`, `date_label`, `title` (the hook), `subtitle` (1 line), `col_left`, `col_right`,
`rows[] = {name, stat, unit}`, `background` (a file under `assets/backgrounds/`),
`footer_left`.
