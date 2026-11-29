# Frontend Layout & Design Blueprint — UrbanAir (CommuteDose)

> **Status:** Design blueprint ready for approval before editing `frontend/src/`.  
> **Mode:** Operate (everyday household & commuter decision tool for both non-tech-savvy users and daily commuters).

---

## 1. Research Takeaways Applied (Sources Inspected)

| Source | Key Principle Adopted |
| :--- | :--- |
| **NN/g Usability (Seniors & Non-Tech Users)** | Plain everyday language (no jargon like *boundary layer* without plain meaning), `16px+` body text, minimum `48×48 px` hit targets, **icon + text label** on every action, zero stacked popups/banners, adjacent plain-language errors. |
| **Google Material Design 3 Typography** | Dual-emphasis scale (1.125–1.20 ratio) using heavier weight + tonal surface shifts—not loud color—to spotlight the active/chosen routine; clean readable body font paired with expressive headings. |
| **Citymapper & IQAir** | Citymapper's stacked plain-language journey card (`Start` / `End` / `Swap` / `Leave Now or Later`) with one primary CTA; IQAir's single headline metric paired immediately with a human verdict (*"Safe"* / *"Unhealthy for Asthma"*), minus IQAir's popup clutter. |
| **shadcn/ui (Base UI / Radix)** | Full-card clickable checkbox/toggle rows (`Field` + `FieldLabel` + `FieldDescription`) so a user taps the whole row, not a tiny 16px box. |
| **Animate UI & Motion** | `draw` SVG checkmark (`pathLength 0 → 1`, `300ms`, `ease [0, 0, 0.58, 1]`) over a calm `120–300ms` surface fill—no cartoonish bounce/pop—paired with `prefers-reduced-motion` support. |

---

## 2. Visual System: Glossy Monochrome (Light & Dark) — No Bento / No Heavy Glass

Users can toggle between **Porcelain Gloss (Light)** and **Obsidian Gloss (Dark)** from the top bar.

### Surface & Ink Tokens (Never pure `#000000` ink or blinding flat `#FFFFFF` canvas)
- **Porcelain Gloss (Light):**
  - Page canvas: `#F4F5F7` (warm alabaster)
  - Elevated glossy card: `#FFFFFF` with subtle top-edge sheen, `1px solid rgba(17, 24, 39, 0.09)` border, and soft drop shadow `0 10px 28px -14px rgba(17, 24, 39, 0.14)`
  - Primary text: `#1E232B` (deep charcoal—never pure black); secondary text: `#4B5563` (WCAG AA/AAA compliant)
  - Active/chosen highlight: `#111418` glossy dark pill/button with `#F8FAFC` text
- **Obsidian Gloss (Dark):**
  - Page canvas: `#0B0C0F` (deep obsidian)
  - Elevated glossy card: `#15171C` with linear gloss highlight (`linear-gradient(180deg, rgba(255,255,255,0.06) 0%, rgba(255,255,255,0) 48%)`) and crisp `1px solid rgba(255, 255, 255, 0.12)` top-lit rim
  - Primary text: `#F1F3F6` (soft pearl); secondary text: `#A8B0BD`
  - Active/chosen highlight: `#F4F6F8` glossy porcelain pill/button with `#14171D` ink

### Typography Hierarchy (Multi-Font, Varied Scale, Zero Tiny Caps-Lock)
- **Display & Headings:** `Bricolage Grotesque` (600 / 700) — warm, approachable geometric-humanist voice.
- **Body, Labels & Controls:** `Public Sans` (400 / 500 / 600) — engineered for civic/everyday legibility.
- **Numeric Telemetry Only:** `JetBrains Mono` (500 / 700, `tabular-nums`) — used **strictly** for dose numbers (`42.1 µg`), percentages (`-62%`), and times (`8:15 AM`).
- **Scale & Caps Rule:**
  - Page hero prompt title: `32px` (`Bricolage Grotesque`, `700`)
  - Key dose number / headline impact: `34px` (`JetBrains Mono`, `700`)
  - Section & Card headings: `20px` (`Bricolage Grotesque`, `600`) — *only* headings (`>= 18px`) may use uppercase if ever styled as a section header; **zero** `11px–12px` caps-lock micro-labels anywhere.
  - Body / inputs / helper text: `16px` (`Public Sans`, `400/500`)
  - Secondary captions / timestamps: `14px` sentence case (`Public Sans`, `400`)
- **"Bulging Out" Key Emphasis Words:**
  - Key actions and health wins inside plain prose (e.g., **"recirculate AC"**, **"cuts exposure by 58%"**, **"avoided 1.76 kg CO₂"**) stand out with `font-semibold`, subtle `1.06em` optical lift, and a crisp high-contrast glossy underline/pill container so anyone scanning spots the point in 1 second.

---

## 3. Page Layout Topology (Single Calm Flow, No Bento Grid)

```text
+-------------------------------------------------------------------+
| UrbanAir · CommuteDose    [Plan Commute] [My Savings]  [Theme] [Out]|
+-------------------------------------------------------------------+
|                                                                   |
|  1. JOURNEY & FAMILY CARD (Glossy Primary Surface, max-w-4xl)     |
|  "Where are you heading today, and who is traveling?"             |
|  +-------------------------------------------------------------+  |
|  | [ Textarea: e.g. School drop 8:15 AM (5 km), office 9:30... ]|  |
|  +-------------------------------------------------------------+  |
|  [Origin (optional)]  <->  [Destination (optional)]  [City: Delhi] |
|                                                                   |
|  WHO IS TRAVELING? (Full-Card Clickable Toggles — 48px+ tall)     |
|  [✓] Grandma (Asthma, Knee-safe)  -> "We'll skip long walks."     |
|  [✓] Child (School Run)           -> "Tracked separately."        |
|  [ ] I have a car with AC         -> "Enables Recirculate option" |
|  [ ] Wearing N95 mask             -> "Cuts street dust by ~85%"   |
|                                                                   |
|  [ Load 30s Demo ]                   [ Find Cleanest Routes -> ]  |
+-------------------------------------------------------------------+
|                                                                   |
|  2. PLAIN-LANGUAGE VERDICT BANNER (Appears after submit)          |
|  "Today at 8:15 AM, trapped morning air is HIGH. Switching to     |
|   [recirculate AC] + leaving 25 min later cuts dose by [58%]."    |
+-------------------------------------------------------------------+
|                                                                   |
|  3. THREE SIDE-BY-SIDE ROUTE CARDS (Equal width on desktop,       |
|     single column on mobile — NO nested bento grids)              |
|  +-------------------+ +-------------------+ +-----------------+  |
|  | Current Routine   | | Best Health Swap  | | Cleanest Choice |  |
|  | (Baseline)        | | [-58% Dust]       | | [-76% Dust]     |  |
|  |                   | |                   | | [Saves 1.7 kg]  |  |
|  | 110.5 ug inhaled  | | 41.9 ug inhaled   | | 27.6 ug inhaled |  |
|  | - Grandma: 34 ug  | | - Grandma: 12 ug  | | - Grandma: 8 ug |  |
|  | - Child: 31 ug    | | - Child: 11 ug    | | - Child: 7 ug   |  |
|  |                   | |                   | |                 |  |
|  | [Choose Routine]  | | [Choose Routine]  | | [Choose Routine]|  |
|  +-------------------+ +-------------------+ +-----------------+  |
+-------------------------------------------------------------------+
|                                                                   |
|  4. TIMING STRIP ("Should I leave 30–60 minutes later?")          |
|  Simple 6-hour bar comparison with plain labels:                  |
|  07:00 (High trap) | 08:00 (Peak) | 09:00 (Clearing) | 10:00 (Safe)|
+-------------------------------------------------------------------+
```

### View 2: `My Savings` (`BudgetSummary`)
- Reached via the explicit **"My Savings"** header tab (`48px` min target, icon + label).
- Three clean summary blocks (no bento clutter): **Dust Kept Out of Lungs ($\mu\text{g}$)**, **Tailpipe $\text{CO}_2$ Avoided (kg)**, **Routines Taken** — followed by a simple chronological list of saved commutes.

---

## 4. Reusable Component & Motion Stack

| Layer | Choice | Why (Reusability + Zero Bloat) |
| :--- | :--- | :--- |
| **Accessible Primitives** | `shadcn/ui` (`@radix-ui/react-checkbox` / `@base-ui/react`) | Bulletproof keyboard nav, ARIA, focus rings, and full-card clickable fields. |
| **Conversational Motion** | `motion` (`motion/react`) + **Animate UI** `draw` checkbox pattern | Smooth `300ms` SVG path-draw checkmarks, subtle `220ms` state-acknowledged helper replies, calm skeleton shimmer during fetch; zero jerky scale-bounce. |
| **Icons** | `lucide-react` (`1.75px` stroke) | Crisp monochrome icons always paired with explicit text labels. |

### Conversational Micro-Interactions (UI Speaks Without Over-Explaining)
1. **Card-Toggle Acknowledgment:** Tapping `"Grandma (Asthma / Knee pain)"` smoothly draws the SVG checkmark (`300ms`), illuminates the card rim, and smoothly reveals a reassuring 1-line acknowledgment right inside the row: *"Got it — we'll protect her lungs and keep walks under 250 m."*
2. **Routine Commitment Morph:** Clicking **"Choose This Routine"** sweeps a subtle progress fill across the button (`200ms`), draws an inline checkmark, updates label to **"Saved to My Savings"**, and elevates that card's glossy border so the user feels certain their choice registered.
3. **Calm Loading Skeleton:** While waiting on Open-Meteo + Groq, 3 monochrome skeleton cards pulse softly (`1.4s` gentle opacity) with plain status copy (*"Checking morning air trap and metro options…"*).
