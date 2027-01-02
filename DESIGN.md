# ArchiTinder Design System

> This is the **single source of truth** for the ArchiTinder frontend design
> system. Anyone touching `frontend/` UI — JSX, layout, colors, animations,
> typography — MUST consult this file before writing code. The design system
> is load-bearing; deviations require explicit justification in the PR
> description.
>
> Editorial rights: admin-owned via PR (sibling of `CLAUDE.md`). Reporter
> updates are not applicable here. Other agents (`front-maker`, `code-review`,
> `app-test` (Claude) / `browser-verify` (Codex)) read but never write.
>
> **Arch redesign, decided 2026-12-31.** This file describes the new design and replaces
> the earlier rules (2026-05-21 and later). The shared parts (colors, fonts, corners,
> buttons, tab bar, progress bar, arch) are in the code. Screens move one step at a
> time, so a screen that has not moved yet keeps its old layout with the new parts. Do
> not redesign an unmoved screen on its own.
> What changed, why, and what to watch out for: `docs/decisions/2026-12-31-arch-redesign.md`.
> Where a mockup and this file differ by a few pixels, this file wins.
> Remove the two sentences about unmoved screens when the last step ships.

---

## Glossary

Mapping between **design-system terms** (code/docs) and **user-facing labels**
(what the user sees on screen). Consult this table first when a term is
ambiguous or you do not know what to search for in code.

| User term (UI label) | Design-system term (code/docs) | Defined in |
|---|---|---|
| **Board** | Board Card (arch card) | §8.7 |
| **Project** | Project Card | §8.6 |

> When a new term mapping appears, add a row here. The spec itself is managed in
> the relevant § section.

---

## 1. Color Tokens

**Default theme: GitHub Light.** Users can freely change the theme with the
theme switcher (see §5).

### 1.1 Surface & Text
GitHub Light values. The other three themes keep their own backgrounds and text
colors; only GitHub Dark also changes (below).
```yaml
bg:         "#FFFFFF"
surface-2:  "#EDF1F6"   # quiet fill: secondary button, input, round top-bar button
text:       "#0B0C0E"   # "ink": text and the strong black button
text-muted: "#535A64"
```
GitHub Dark:
```yaml
bg:         "#0B0C0E"
surface:    "#1C1F24"
surface-2:  "#25282D"
text:       "#F2F4F7"
text-muted: "#B4BCC7"
```
Tokens not listed keep their current value.

### 1.2 Accent (themed)
All four themes stay (user decision 2026-12-31). The mockups are drawn in blue;
**buttons, selected states, the progress bar and the tab bar's active pill use the
theme's own accent**, so they are orange in Ayu Light and pink in SynthWave '84.

| Role | Token | GitHub Light | GitHub Dark | Ayu Light | SynthWave '84 |
|---|---|---|---|---|---|
| Fill under white text | `--accent-1-fill` | `#1B6FE8` | `#1B6FE8` | `#C05405` | `#DC009F` |
| Focus ring, icons, titles from 24px | `--accent-1` | `#1B6FE8` | `#5C9DFF` | `#FA8D3E` | `#FF7EDB` |
| Small accent text (links, values) | `--accent-1-text` | `#1459BD` | `#5C9DFF` | `#A84904` | `#FF7EDB` |
| Tint: chip, progress track | `--accent-tint` | `#D5E6FF` | `#17335C` | `#FFE3CC` | `#552C5C` |
| Text on the tint | `--accent-tint-text` | `#0C3F8C` | `#CFE2FF` | `#8A3B03` | `#FFD0F1` |

White on a fill and text on a tint must reach 4.5:1 in every theme.

A darker shade of the accent (the ground on an accent card, the type bars) is mixed from
the fill, so it follows the theme: `color-mix(in srgb, var(--accent-1-fill) 80%, #000)`,
and 64% for the shadow under the arch.

### 1.2a Fixed-role colors
| Token | Light themes | Dark themes | Use |
|---|---|---|---|
| `--color-strong-fill` / `--color-strong-text` | `#0B0C0E` / `#FFFFFF` | `#FFFFFF` / `#0B0C0E` | strong button (§8.2) |
| `--tabbar-bg` | `#0B0C0E` | `--color-surface` (SynthWave: `--color-surface-2`) | tab bar (§3.3) |
| `--color-toast-bg` | `#0B0C0E` | `--color-surface-2` | toast (§8.11) |
| `--color-progress-track` | `--accent-tint` | `--accent-tint` | progress bar (§8.13) |
| `--color-tint-page` | `--accent-tint` | 40% `--accent-tint` on `--color-bg` | page behind result cards and report |
| `--color-card` | `--color-bg` | `--color-surface` | card on that page |

### 1.3 Destructive / Skip (themed)
**Each theme defines a red tone that fits its light/dark character.**
Current default (GitHub Light):
```yaml
destructive: "#D73A49"
```
Other themes (the theme switcher changes this in lockstep):
- Ayu Light → `#E5524B`
- GitHub Dark → `#F85149`
- SynthWave '84 → `#FF6188`

The filled red button (§8.4) has its own pair, so its label keeps a contrast of 4.5:1:

| | GitHub Light | GitHub Dark | Ayu Light | SynthWave '84 |
|---|---|---|---|---|
| `--color-destructive-fill` | `#D73A49` | `#F85149` | `#C93A33` | `#FF6188` |
| `--color-destructive-fill-text` | `#FFFFFF` | `#0B0C0E` | `#FFFFFF` | `#0B0C0E` |

### 1.4 Scrim (themed)
Black-alpha overlay family for **content-over-content separation** — modal /
dialog backdrops and the opaque end of photo-caption gradients. Not for
shadows (see §8.6 `card-shadow`, which stays a literal box-shadow).

| Token | Purpose |
|---|---|
| `--color-scrim-modal` | **every modal / dialog / bottom-sheet backdrop** (alpha 0.4 in all themes) |
| `--color-scrim-strong` | heaviest overlay — opaque end of a photo-caption gradient |
| `--color-scrim` | photo overlay behind white text (hero / caption gradients) |
| `--color-scrim-soft` | lighter photo veil / hover veil |

**Decision 2026-09-26:** modal backdrops use `--color-scrim-modal` (0.4) —
the page behind stays readable, so a dialog feels like a step within the flow,
not a hard interruption. The heavier `--color-scrim*` family is reserved for
**white text on photos**, where legibility needs the darker veil. Never use a
literal `rgba(0,0,0,…)` backdrop.

Current default (GitHub Light):
```yaml
scrim-modal:  "rgba(0,0,0,0.4)"      # SynthWave '84: rgba(26,22,37,0.40)
scrim-strong: "rgba(0,0,0,0.93)"
scrim:        "rgba(0,0,0,0.65)"
scrim-soft:   "rgba(0,0,0,0.55)"
```
Other themes (the theme switcher changes this in lockstep):
- Ayu Light → same as GitHub Light (light ground, black-alpha reads correctly as-is)
- GitHub Dark → alpha raised (`0.94 / 0.78 / 0.68 / 0.18`) — a black veil over an
  already-dark ground (`#0d1117`) needs more opacity to still read as
  "deepening further"
- SynthWave '84 → alpha raised **and** tinted toward the theme's own
  purple-navy ground (`rgba(26,22,37,…)` instead of neutral black) — a neutral
  black scrim over this hue reads as muddy grey rather than a deepening

### 1.5 Arch and scene colors (not themed)
The arch and the scene behind it look the same in all four themes, because the arch
is the product's character (user decision 2026-12-31). These are the only colors
that do not change with the theme; keep them in one place, with the arch component.
One exception: the four circle colors behind an initial in the message list (§8.16).

```yaml
arch-body:    "#0B0C0E"
arch-window:  "#2F80F5"
arch-eyes:    "#FFFFFF"
arch-body-on-dark: "#D9DDE3"   # ONLY the search first screen, the chat result, login and the people empty state, dark themes
arch-body-white:   "#FFFFFF"   # ONLY on an accent stage card (§8.15) and peeking over a report sheet
scene-sky:    "#9CC6FF"
scene-ground: "#6FB583"
scene-shadow: "#4C9464"   # flat ellipse under the arch
```
A stage card keeps the ink (`#0B0C0E`) and white of its two buttons in every theme, since
the card itself is always the accent (`StageCard.module.css`).

The grey body exists because white glares on the dark background. Every other arch
keeps its colors in dark themes.

These are the colors of the **basic arch** and its scene. A **persona arch** (§8.12) has
its own body, window and scene colors, matched to its body. They are fixed drawing data,
the same in all four themes, and live only in `frontend/src/components/archColors.ts` and
`archParts.tsx`.

---

## 2. Typography

**Titles: Jua. Everything else: IBM Plex Sans KR.** Both are fixed; there is no font
choice in the app (user decision 2026-12-31, §6).

### 2.1 Font Family
```yaml
font-family-title:  '"Jua", "IBM Plex Sans KR", sans-serif'
font-family:        "IBM Plex Sans KR"
font-stack:         '"IBM Plex Sans KR", "Noto Sans KR", "Apple SD Gothic Neo", "Malgun Gothic", "맑은 고딕", system-ui, -apple-system, BlinkMacSystemFont, sans-serif'
```

**Fallback policy** — guarantees Korean glyph availability per environment:
1. **Primary**: web font (loaded from Google Fonts)
2. **Web fallback**: Noto Sans KR — more likely to be cached already
3. **macOS / iOS**: Apple SD Gothic Neo
4. **Windows**: Malgun Gothic
5. **Last resort**: `system-ui` / `sans-serif`

Korean names (`맑은 고딕`, etc.) are listed alongside the English
names in case the OS locale fails to match the English name.

### 2.2 Type Scale — 7 steps, one scale for every viewport
Decided 2026-12-31. The five steps of 2026-09-26 stay; the redesign adds two large ones for Jua titles.

| Token | Size | Font | Role |
|---|---|---|---|
| `--fs-hero` | 44 | Jua | search first screen title only |
| `--fs-display` | 30 | Jua | page title, report name, sheet title, title on an arch card |
| `--fs-title` | 24 | Jua | smaller title |
| `--fs-heading` | 20 | body | section title, stat number |
| `--fs-emphasis` | 16 | body | card title, button, input |
| `--fs-body` | 14 | body | body text, chip, small button |
| `--fs-caption` | 12 | body | caption, meta, tab bar label, badge |

- No other font sizes. Folding the mockup's values: 11 → 12, 13 → 14, 15 / 17 → 16,
  18 → 20, 26 / 27 / 28 / 32 → 30.
- One exception: the Archibe wordmark in the top bar is 18.
- No mobile override: the same size is used on every viewport.

### 2.4 Weights
| Token | Weight | Use |
|---|---|---|
| `--fw-regular` | 400 | body |
| `--fw-medium` | 500 | captions, secondary labels |
| `--fw-semibold` | 600 | buttons, tabs, emphasized text |
| `--fw-bold` | 700 | titles, headings, stat numbers |

### 2.5 Font-weight discipline
**Maximum 700. 800/900 forbidden.** The "premium, sleek, confident" tone is
expressed through letter-spacing, whitespace, and palette — not weight.

### 2.5a Two fonts, one job each
- Jua is for titles at 24 and above. It has one weight (400): never set it bold.
- Everything below 24, and all running text, is IBM Plex Sans KR.
- No third font.

---

## 3. Layout & Shape

### 3.1 Border Radius Scale (tokenized)
Roles and values decided 2026-12-31.

| Token | Value | Role |
|---|---|---|
| `--radius-lg` | 36px | large cards (arch card, report card) and bottom-sheet top corners |
| `--radius-md` | 24px | photo cards, tiles, the white label plate on a card, panels |
| `--radius-sm` | 16px | text areas, chat bubbles, small thumbnails |
| `--radius-xs` | 8px | skeleton lines and other small inner elements |
| `--radius-pill` | 999px | **every button incl. primary CTA**, one-line inputs, chips, tags, segmented controls, tab bar |

- **Use the token directly: `border-radius: var(--radius-md)`.** The tokens
  already carry `px`. `calc(var(--radius-md) * 1px)` is invalid CSS
  (`px × px`) and silently renders square corners — never use it.
- Pick the token by role, not by size. A low element (under about 56px) never takes 24 or 36.
- A skeleton uses the corner of the card it stands in for.
- `50%` stays for circles (avatars, circular icon buttons).

### 3.2 Touch Target
```yaml
touch-target-mobile:  44    # Apple HIG recommendation
touch-target-desktop: 32    # exploits mouse precision
```

**Floating circle buttons** (back, logout, share, bell, settings, carousel
arrows, modal close, photo-hero buttons) — decided 2026-09-26:
- Visual size `--icon-btn-size` 28px, icon `--icon-size` 16px, stroke 2.
- Hit area `--icon-btn-hit` 44px — an invisible expanded target around the
  28px circle, so the small visual still meets the 44px mobile target.
- One shared component renders all of them; no page builds its own circle.
- **Top bar exception (2026-12-30, user decision):** circles in the fixed top bar
  (`PageTopControls`) are 44px visual, icon 20px, stroke 1.8, no border,
  `--color-surface-2` background. Left: back (detail pages), refresh (every page),
  settings (own profile), in that order; search and swipe keep one button there
  (new conversation / exit). Archibe wordmark centre, bell right; on the own profile a
  share button stands left of the bell and opens the business card (§8.17). Theme and language are
  changed in Settings > Appearance and logout is in Settings; only login and
  onboarding, where Settings is not reachable, keep the theme and language pills:
  44px high, same surface, no border, selected option on `--color-strong-fill`.

### 3.3 TabBar Height (conditional)
```yaml
tabbar-height: 64    # solid capsule, icon + label
```
Solid black capsule (`--tabbar-bg`, §1.2a), 16px from the sides.
No glass, blur or transparency. Five tabs: 검색 / 탐색 / 소셜 / 메시지 / 프로필, icon
with a 12px label. The active tab is an `--accent-1-fill` pill with white icon and
bold label, and the pill slides (§3.3a). Content scrolls behind the capsule.
While the user scrolls or touches the page the capsule shrinks to icons only
(`--tabbar-height-compact`, 48px); tapping it brings the labels back.

Tokens: `--tabbar-height`, `--page-height` (full viewport, `100dvh` with
`100vh` fallback) and `--tabbar-clearance` (capsule + gap + safe-area + 12px).
Every page shell is `height: var(--page-height)`; every scroll container ends
with `padding-bottom: var(--tabbar-clearance)` so the last content scrolls
above the capsule; viewport-locked stages (Discovery / Swipe / Assessment)
reserve the clearance so the card is never covered; fixed bottom elements
(toasts, composers, action bars) sit at `var(--tabbar-clearance)`. Never a
hand-written `calc(100vh - 64px)`.

### 3.3a Selection controls — one sliding component
Decided 2026-09-27: every "pick one of N" control is `SegmentedControl`
(`components/SegmentedControl.tsx`) — the TabBar, the 한/EN and light/dark pills,
the people/competition toggle, and the underline `Tabs`. A single highlight
(pill or 2px underline) **slides** to the selected option
(`transform` + `width`, `var(--motion-normal) var(--motion-ease)`); no
per-option on/off backgrounds. This is interaction motion — it does not honor
`prefers-reduced-motion`. No animation on first mount. New selectors must use
this component, never a hand-rolled active background.

### 3.5 Motion Tokens
All transitions use only the tokens below. Inline ms / cubic-bezier hardcoding
is forbidden.

**Duration (4 tiers)**
```yaml
motion-fast:    180ms   # micro: hover, focus border, chip toggle, filter
motion-normal:  220ms   # standard: transforms, lifts (most frequently used)
motion-slow:    400ms   # fade-outs, color shift
motion-flip:    500ms   # heavy: Discovery card 3D rotateY flip
```

**Easing (2)**
```yaml
motion-ease:     cubic-bezier(0.4, 0, 0.2, 1)   # most transforms/lifts (Material standard)
motion-ease-out: cubic-bezier(0, 0, 0.2, 1)     # decelerate fade
```

**Usage example**
```css
.button       { transition: transform var(--motion-normal) var(--motion-ease); }
.input        { transition: border-color var(--motion-fast),
                            box-shadow   var(--motion-slow) var(--motion-ease-out); }
.card-flip    { transition: transform var(--motion-flip) var(--motion-ease); }
```

### 3.5a Reveal / Entrance Motion (persona report, 2026-10-22)

Used by the persona report page and result cards (`docs/decisions/2026-10-22-persona-report-redesign.md`).
Content "appears as you scroll" instead of paging; the reveal is decoration, never a gate.

**Rules**
1. A block reveals once, when ≥ 15 % of it enters the scroll container
   (`IntersectionObserver`, `unobserve` after the first reveal). No re-play on scroll back.
2. Reveal = `opacity 0 → 1` + `translateY(26px) → 0`, `motion-ease-out`. Tags use a
   smaller lift (`translateY(10px) scale(.85)`).
3. Siblings stagger via a per-element delay (`--d`), 60 ms steps for chips, 100–200 ms
   for text blocks. Total stagger inside one section ≤ 700 ms.
4. Data-bearing graphics may animate their data once on reveal (taste spectrum dots
   travel from the centre to their value, row-staggered). Values are never hidden behind
   the animation: the final DOM state is the real value.
5. **`prefers-reduced-motion: reduce` → every reveal is skipped (content is visible
   immediately), the spectrum renders at its final values, toasts appear without motion.**
6. Toasts: 2 s visible, fade in with `motion-normal`, no stacking (a new toast replaces the old).

**Durations**
```yaml
reveal (opacity/transform):  700ms  # not one of the 4 tiers; looked at in the report step (§11)
name letter-spacing settle:  900ms  # looked at in the report step (§11)
spectrum dot travel:         900ms  # cubic ease-out; looked at in the report step (§11)
card/dots indicator:         motion-normal / motion-ease
```

---

## 4. Design Philosophy

- **Aesthetics: flat, bold, friendly.** Large areas of one color, round shapes, big
  Jua titles, and one character: the arch. Building photos stay the most detailed
  thing on the screen; everything around them is plain.
- **No decoration by effect**: no gradients, glass, blur, glow or shadows as
  ornament. Two exceptions carry meaning: the dark fade that keeps white text
  readable on a photo (§8.6), and the shadow under the draggable swipe card.
- **One strong thing per screen**: either the arch, a photo or a title is large,
  not all three.
- **Gesture-friendly**: cards are swiped; buttons that do the same thing stay
  visible.
- **Implementation — CSS variables + Inline hybrid**
  - **CSS variables own**: themeable values — color, font, spacing tokens,
    motion tokens, radius, etc. (see §3.5 motion, §1 color).
  - **Inline styles own**: fixed / one-dimensional values — one-off layout,
    dynamically computed values.
  - **Forbidden**: Tailwind, Bootstrap, MUI, Chakra, styled-components, emotion,
    and other external UI / CSS-in-JS libraries.
  - **Allowed**: plain CSS files (`tokens.css`, see §10.2), CSS Modules.
  - Rationale: editing a token applies a consistent change everywhere + zero
    runtime overhead + minimal bundle size.
- **Hover implementation**: visual transitions (color, shadow, transform) use
  **only the CSS `:hover` pseudo-class.** The inline `onMouseEnter/Leave` +
  React-state pattern is retired — performance and simplicity first.
- **Theme switching**: only explicit user choice is honored. No automatic
  `prefers-color-scheme` switching.
- **Line-clamp**: 2-line clamp applies only to card titles. Other text wraps
  naturally.

---

## 5. Theme Switcher (end-user facing)

ArchiTinder provides a feature that lets **the user freely choose a color
theme.**

### 5.1 Exposure
- The theme selection button is a chip composed of a **background color +
  accent color**.
- Each chip visually previews its theme's background + accent.
- Clicking switches instantly (no page reload).

### 5.2 Chip Spec (example)
```yaml
chip-bg-preview-size:     20    # diameter of the background-color preview circle (px)
chip-accent-preview-size: 12    # diameter of the accent-color preview circle (px, overlapped on the bg)
chip-padding:             "6px 14px"
chip-radius:              999
```

### 5.3 Candidate Themes
- **GitHub Light** ← default
- Ayu Light
- GitHub Dark
- SynthWave '84

### 5.4 Exposure Location
- Exposed inside **Profile tab → Settings section → Appearance**.
- Does not clutter the main UI (header / sidebar) — the theme is not a
  frequently changed setting.
- Same location on mobile and desktop (inside Profile → Settings).

### 5.5 Persistence
- **Stored on the user account (cross-device).**
- Logged-in users: stored as a server-side user preference → the same theme
  applies automatically on other devices.
- Guests: applied only for the session (next visit reverts to the default
  GitHub Light).
- No automatic `prefers-color-scheme` switching (settled in §7).

### 5.6 Labels / Copy
- Section title: **"Appearance"**
- Sub-item: **"Theme"** (theme chip list).

---

## 6. Font Switcher — removed
Removed by user decision 2026-12-31: titles are Jua and body text is IBM Plex Sans KR
for everyone (§2). Accounts that had chosen Noto Serif KR get the fixed fonts.

---

## 7. Responsive Layout

ArchiTinder is mobile-first but must also behave naturally on desktop.

### 7.1 Mobile (≤ 768px)
- Bottom tab bar, five tabs with labels (§3.3).
- Page left/right padding 16px.
- Card grid: 2 columns.
- iOS Safe Area support (`padding-bottom: env(safe-area-inset-bottom)`).

### 7.2 Desktop (≥ 769px)
- Left 220px fixed sidebar nav (vertical, icon + label).
- Main content area: no horizontal scroll, max-width 1200px.
- Card grid: 3 columns.
- Page left/right padding 32px.

### 7.3 Breakpoints
```yaml
breakpoint-mobile-max:  768   # ≤ 768px → mobile layout
breakpoint-desktop-min: 769   # ≥ 769px → desktop layout
```

---

## 8. Components

### 8.1 Primary Button
```css
background: var(--accent-1-fill);
color: #fff;
border: 0;
border-radius: var(--radius-pill);
min-height: 50px;
padding: 0 20px;
font-size: var(--fs-emphasis);
font-weight: 700;
```
On an accent-colored card or sheet the primary button is white with ink text.
Flat: no gradient, border, shadow or glow. Same states for every button in §8.1 to §8.4:
- hover: the fill darkens by 8%; nothing lifts.
- pressed: `transform: scale(0.97)`, `--motion-fast`. With reduced motion only the color changes.
- focus: 2px `--accent-1` ring, 3px away from the button.
- disabled: opacity 0.5.

Use the classes in `components/Button.module.css` (`.cta`, `.strong`, `.secondary`,
`.chip`); do not restyle a button in a page.

### 8.2 Strong and Secondary Buttons
- **Strong**: `--color-strong-fill`, `--color-strong-text`. For the one action that moves the
  main flow on, such as "이 세 장으로 스와이프 시작". Dark themes: white fill, ink text.
- **Secondary**: `--color-surface-2` fill, `--color-text` text, no border.

Same shape and size as §8.1. A row holds at most one primary or strong button.

### 8.3 Chips
`--accent-tint` fill, `--accent-tint-text` text, pill, 14px. Selected: `--accent-1-fill`
with white text. Replaces the ghost button.

### 8.4 Destructive Button
For an action that cannot be undone or that cuts a person off: delete, block, unfollow, close the
account. Filled, same shape, size and states as §8.1 (2027-01-01; before, a red outline).

```css
background: var(--color-destructive-fill);
color: var(--color-destructive-fill-text);
```

Class `.destructive` in `components/Button.module.css`. `--color-destructive` stays the color of
red text and error marks; the fill is its own token so the label always has a contrast of 4.5:1.

### 8.5 Input
`--color-surface-2` fill, no border, no blur. One line: `--radius-pill`, 52px high.
Several lines: `--radius-sm`. Focus: 2px `--accent-1` ring. The search input on the
first screen is the exception: `--accent-1-fill` with white text.

### 8.6 Project Card (Discovery canonical)
The swipe card keeps its layout, flip and photo fade. The three cards in a chat result
are different: a photo card (`--radius-md`) with a white label plate holding name and
place, no text on the photo.

ArchiTinder's core card — combines the image-overlay card, the 3D flip, and the
back-face gallery.

**Front face**
```
+-------------------------------+
|  [project main image]      ↻  |  ← flip hint top-right
|                               |
|                               |
|         (gradient fade)       |
|                               |
| Title (h2, 20px, 700)         |
| Architects (14px, 60%)        |
| ─────── divider ───────       |
| YEAR  | LOCATION | PROGRAM    |  ← 3-col info grid
| 2004  | Kanazawa | Museum     |
+-------------------------------+
```

```yaml
card-radius: "var(--radius-md)"
card-shadow: "0 12px 32px rgba(0,0,0,0.3)"
card-bottom-gradient: "linear-gradient(180deg, transparent 30%, rgba(0,0,0,0.82))"
card-text-color: "#fff"
card-title: 20px / 700 / line-clamp 2
card-architects: 14px / regular / rgba(255,255,255,0.6)
card-divider: "1px rgba(255,255,255,0.15)"
card-info-label: 12px / 600 / rgba(255,255,255,0.5)
card-info-value: 14px / 600 / #fff / single-line ellipsis
card-info-columns: 3  # YEAR + LOCATION + PROGRAM
card-info-layout: "flex / justify-content: space-between"
```

**Back face (3D rotateY)**
- Click anywhere on the card → `transform: rotateY(180deg)` on the inner
  wrapper.
- Back face: full-bleed horizontal-scrolling gallery of sub-images.
- `scroll-snap-type: x mandatory` for clean image-per-frame snapping.
- Left/Right chevron arrows (32px, dark blur) as a visual affordance.
- Bottom action: "View N photos" (사진 N장 보기), a white pill: 50px, full width, ink
  text (`#0B0C0E`) 16px bold, 18px icon, in every theme. Same in the chat result card.

```yaml
flip-perspective: 1200px
flip-duration: 0.5s
flip-easing: "cubic-bezier(0.4, 0, 0.2, 1)"
back-action-gradient: "linear-gradient(to top, rgba(0,0,0,0.96) 0%, rgba(0,0,0,0.65) 45%, rgba(0,0,0,0.18) 80%, transparent 100%)"
```

**Geometry**
```yaml
card-aspect-ratio: "4 / 5"   # portrait, Tinder-like ratio
                              # mobile: fills screen (flex:1) / desktop: explicit 4/5
```

**Border / Hover policy**
- **No border** — the card edge is expressed only with `radius-md` +
  `box-shadow: 0 12px 32px rgba(0,0,0,0.3)` (avoids conflict with the
  background image / gradient).
- **No hover effect** — Discovery is a swipe-centric UX; hover is not a natural
  interaction. Card actions happen only through click (flip) / swipe /
  Like·Skip buttons.

**Interaction** — every per-environment input method is supported equally.

| Action | Mobile | Desktop |
|---|---|---|
| **Skip** (← swipe) | left swipe gesture | `ArrowLeft` key OR mouse left-drag OR ✕ button click |
| **Like** (→ swipe) | right swipe gesture | `ArrowRight` key OR mouse right-drag OR ♥ button click |
| **Flip (front ↔ back)** | tap the card photo | `Enter` key OR photo click |

Principles:
- **Drag threshold**: a swipe is confirmed at ≥ 25% of card width of movement;
  below that, spring back to position.
- **Keyboard visibility**: shortcut listeners are bound only while the active
  screen is Discovery (disabled on other screens).
- **Focus state**: explicit focus ring (`:focus-visible`) on cards/buttons for
  keyboard users.

**Text legibility** — the same black gradient fade is applied to both
Front/Back faces. Because white text sits on real project photos (varied
tones), a black fade at the bottom secures contrast. After comparing 8
alternatives (glassmorphic panel / solid scrim / text-shadow / per-element
chips / mix-blend, etc.), the black gradient fade was the most natural, does
not obscure the photo, and gives reliable legibility.

Front:
```css
.discovery-face.front::before {
  content: ""; position: absolute; inset: 0;
  background: linear-gradient(180deg, transparent 30%, rgba(0,0,0,0.82));
}
```

Back (the fade behind the photo button):
```css
.back-action {
  background: linear-gradient(to top,
    rgba(0,0,0,0.96) 0%,
    rgba(0,0,0,0.65) 45%,
    rgba(0,0,0,0.18) 80%,
    transparent 100%);
}
```

Core principles:
- All white text on the card sits **on top of the bottom black gradient**.
- No separate panel/scrim/chip background — the gradient is the only legibility
  aid.
- The photo button is the one filled shape on it (2027-01-02; before, plain text).

### 8.7 Board Card (Boards canonical)
A board on the profile, and a person's board in the social list, is an **arch card**.

```yaml
aspect:        "2 / 3"          # two columns, 14px gap
radius:        "var(--radius-md)"
background:    "scene sky, ground 104px or more, so the arch stands above the plate"   # §1.5, matched to the persona arch
arch:          "60% of the card width, standing on the ground"
label-plate:   "white, 8px inside the card edges, radius var(--radius-sm), padding 9px 12px"
label-title:   "--fs-body / 700, two lines at most"
label-meta:    "--fs-caption, muted: 공개, 건물 10개"
```
- The plate is white in every theme, with ink text, because the scene is not themed.
- The card is flat: no border, shadow or lift.
- Every board gets one. With a report it is the persona arch, without one the basic arch
  (§8.12). A building photo is not a fallback.

### 8.8 Loading State (Skeleton + Spinner combination)
- **Card / list skeletons** → **Skeleton** (mimics the real layout with radius +
  gray blocks).
- **Buttons / short actions** → **inline spinner** (replace the button label
  with a spinner, disabled).
- The own profile paints from the last response kept in memory and refreshes behind it;
  a first visit shows a skeleton of the page, never a line of text.
- No shimmer animation (performance cost + unrelated to the Vibe keywords).

```yaml
skeleton-bg:           "var(--accent-tint)"
skeleton-radius:       "var(--radius-xs)"   # 8px
skeleton-block-height: 16                   # one text line; cards use aspect-ratio
spinner-size:          20
spinner-stroke-width:  2
spinner-duration:      "1.2s"   # one rotation
```

### 8.9 Error / Empty State (3-tier)
| Scenario | Pattern | Location |
|---|---|---|
| No data at all (e.g. first board, end of recommendations) | **Empty component** — the arch (§8.12) + title + one-line description + one button | page / list area |
| Component load failure (network/server) | **Inline Error** — specific message + "Try again" button | the component's own slot |
| Action failure (save/send, transient) | **Toast** (§8.11) | bottom-center |

Principle: **never build a catastrophic full-screen error** — always isolate at
the component level so the user can keep using the rest.

### 8.10 Sheet and Dialog
Two kinds of window (decided 2027-01-01). **One question answered with a button is a dialog;
everything else is a sheet.** `window.confirm` and `window.alert` are not used.

| | **Sheet** (`Modal`) | **Dialog** (`ConfirmDialog`) |
|---|---|---|
| For | choosing, typing, looking at something | one question, or one short result |
| Phone (≤768px) | rises from the bottom, full width | in the middle, 24px from each side |
| Desktop (≥769px) | in the middle, max 480px | in the middle, max 360px |
| Title | Jua `--fs-display` 30px, left | Jua `--fs-title` 24px, left |
| Text | 16px `--color-text-muted`, left | the same |
| Close | 44px round button on `--color-surface-2`, tap outside, ESC | no ✕ and no handle: the buttons answer it; tap outside and ESC mean "cancel" |
| Corners | `--radius-lg`, on a phone only the top ones | `--radius-lg`, all four |

- Ground `--color-card`, padding 24px, backdrop `--color-scrim-modal` (0.4, §1.4).
- Buttons are the shared classes (§8.1, §8.2, §8.4). Two stand side by side, the quiet one left;
  three stand one above the other, the main one on top. One button takes the full width.
- When the action itself is called "취소" (unfollow: "팔로우 취소"), the quiet button says "닫기".
- Copy: the title is the question or the result, one or two short sentences below it, 해요 tone.
- A sheet is at most 85vh high, has a 36×4px handle on a phone and slides up in `--motion-flip`
  with `--motion-ease`. A window that holds unsaved work (photo crop) ignores a tap outside.
- Exceptions: the business card (§8.17) keeps a 24px title so the card fits.

Sheets today: save board, e-mail check, close account, photo edit, work, report a person, both
report sheets, personality type, business card. Dialogs: regenerate report, delete board, leave discovery,
stop swiping, first skip, new conversation, refresh with unsaved input, unfollow, block, report
received, work uploaded.

### 8.11 Toast
- **Position**: **bottom-center** (does not cover the mobile nav bar, natural on
  desktop too).
- **Duration**: **3s** default (the longer-toast option is 5s).
- **Style**: ink pill with white bold text, no border or blur.
- While the swipe pill (§8.18) shows, the toast sits 54px higher, above it.

```yaml
toast-position:       "bottom-center"
toast-bottom-offset:  "var(--tabbar-clearance)"  # above the floating capsule
toast-duration:       3000   # ms
toast-duration-long:  5000   # ms (long / important messages)
toast-bg:             "#0B0C0E"   # dark themes: --color-surface-2
toast-radius:         "var(--radius-pill)"
toast-padding:        "10px 16px"
toast-enter:          "var(--motion-normal) var(--motion-ease)"    # slide-up + fade-in
toast-exit:           "var(--motion-fast) var(--motion-ease-out)"  # fade-out
```

Type color tints:
- info: default
- success: `border-color: var(--accent-2)`
- warning: `border-color: var(--accent-3)`
- error: `border-color: var(--destructive)`

### 8.12 The Arch
A small arch-shaped robot: two legs, a window for a face, two eyes. It is the app
icon turned into a character, and it replaces the AI-made building picture on result
cards, saved reports, social cards and profile boards.

- **Three kinds, one component.** The **persona arch** (페르소나 아치) belongs to one report:
  body, greenery on its head (vines or a little grass) and an object beside it, put together from pre-drawn parts by
  rule, never by an image AI. The **basic arch** (기본 아치) is the black one. The
  **special arch** (특별 아치) belongs to a person: body color, eyes, head part from the
  personality type, and a bag. Rules: `docs/decisions/2027-01-02-special-arch.md`. Do not call
  any of them "내 아치".
- Special arch: profile and business card (§8.17). Without a visible type (not assessed, or
  hidden) it is the basic arch with a yellow bag, and the page does not say why.
- Persona arch: report, result cards, board cards in the social list and on the profile,
  board cover. Basic arch: search, chat result, loading, taste found, empty messages, and
  boards without a report.
- Which parts a report gets is decided on the server and stored with the report. The rules:
  `docs/decisions/2026-12-31-persona-arch-rules.md`. No value or an unknown body draws the
  basic arch; an unknown thing on the head or beside it is left out. Since 2027-01-02 the other
  six head parts are hidden on screen only (`readPersonaArch`).
- A new part needs a drawing, a rule, a sentence in Korean and English, and the user's OK.
- The object beside the arch stands still while the arch walks; arch and shadow then
  move left by 8% of the scene width so the object fits.
- A tall thing on the head never touches the top of the scene: the arch gets a little
  smaller instead.
- Colors: §1.5. The happy face (curved eyes) is only for good news about taste: taste
  found, ten likes, limit reached. The sad face slumps and is only for "analysis failed".
- One arch per view, except lists where each card has its own and the swipe pill (§8.18).
- It moves slowly and in small steps (sway, peek, walk). With
  `prefers-reduced-motion: reduce` it stands still.
- It is decoration for screen readers (`aria-hidden`), unless it is the only content.
- A prepared text (no AI) that says why the arch looks as it does stands under the report name and in the share
  text. It is made from the same parts, so it always matches the picture and carries no AI
  label. Without a stored arch the place stays empty.

### 8.13 Progress Bar
10px high, pill, `--accent-tint` track, `--accent-1-fill` bar. Label left and percent
right above it, both 14px.

### 8.14 Personality Type
Tapping the special arch band at the top of a profile (§8.16) opens a bottom sheet: type name
in words, what the type means, why the arch looks as it does (small arch and two sentences on
`--color-surface-2`), the type bars and "다시 진단하기". The profile photo does not flip; tapping
it only changes the photo.

**Type bars** (2027-01-02, they replaced a pentagon that read as a score and did not show where
the 16 types come from):
- Four rows in the order of the type name: 작업방식, 협업방식, 역할성향, 접근태도. Both words stand
  above a 14px track; the fill grows from a centre line to the side the person leans to, and
  that word is bold with its percent (50 to 100%).
- Below them the four leaning words as pills joined by "+", the same words as the type name.
- 결정속도 is not part of the type, so it has no bar, only a muted line.
- **Another person**: a 20px ring on each track marks the viewer. Without a visible result the
  band cannot be tapped, and the page does not say why.
- **Not assessed yet**: the same tracks, empty, with both words muted.
- The result screen of the assessment shows them on an accent card: a darker shade of it
  (§1.2) for the track, white for the fill.

### 8.15 Arch Scene and Stage Cards
**Scene** — a flat drawing in three layers: sky, a ground strip at the bottom (20 to 35%
of the height), and the arch standing on the ground with a flat ellipse shadow under it.
Colors: §1.5. Used on reports, result cards, board cards and the empty messages page.

**Stage card** — the message card that takes the place of a photo card in a deck (taste
found, ten likes collected, limit reached, analysing, failed):
- `--accent-1-fill` card, `--radius-lg`, same size as the photo card; a strip of the
  darker shade as ground; the arch on it.
- Centered Jua title (`--fs-display`) and one 16px line, both white.
- Buttons at the bottom, 14px from the sides: white primary right, and left of it one quieter
  button in `rgba(255,255,255,.2)` with white text.
- Two plain cards peek out below it, lighter shades of the same accent.
- Eyes: happy for "taste found", "ten likes" and "limit reached", sad for "failed", open for
  "analysing".
- Above the arch: fireworks on "ten likes collected" only ("limit reached" has none,
  2026-12-31), three pulsing dots while analysing, four falling lines when it failed. They
  are part of the drawing: fixed colors, no motion with `prefers-reduced-motion: reduce`.
- A button does exactly what swiping the card to its side does.

### 8.16 Screens
What is specific to a screen. Everything else follows the parts above. Page side padding
is 16px; titles and running text sit 22px from the edge.

| Screen | Layout |
|---|---|
| **Login** | No card (2027-01-02). Arch (116px) and the tagline (`--fs-display`) centred in the free space; Google as a secondary button, the old ID login as a quiet text button and the legal links at the bottom |
| **Create profile, consent** | Page background `--color-tint-page`, one white card (`--color-card`, no shadow, no border) with the title, fields, role chips and the accent button (2027-01-02). Top bar pills on `--color-card` |
| **Search, first screen** | Left-aligned title (`--fs-hero`), one 16px muted line, the arch walking along the top of the input. Input: accent pill at the bottom, white text, black round send button |
| **Chat result** | User bubble in the accent, right. Recognised words as chips, then an underlined "word is wrong" link. The arch leans in with a short speech bubble (`--color-surface-2`). Three photo cards, then the strong button |
| **Swipe** | Progress bar under the top bar, photo card deck (§8.6), swipe pill (§8.18) |
| **Taste found** | Stage card with the full progress bar above it |
| **Result cards** | Page background `--color-tint-page`. Three cards side by side, 10px apart, the next one peeking in: scene + name + description + spectrum; accent card with the taste tags and the description (the pattern text above them is off, #691); closing scene card with the save button |
| **Report** | One scroll on `--color-tint-page`, the top bar stays in place: scene with a button that saves the picture (own report only), then white and accent sections. Name (`--fs-display`), persona arch sentence (§8.12), spectrum, tags and description (pattern text off, #691), buildings |
| **Report sheets** | Wrong word and wrong card open the same kind of bottom sheet; the user picks what is wrong and sends it. On a wrong card the tags stand in two labelled rows, "이 건물에 있다고 나온 태그" and "없다고 나온 태그", without ✓ or ✕ (2026-12-31); an empty row is hidden |
| **Discovery** | Photo card deck; stage cards for ten likes, limit, analysing, failed |
| **Social** | Large 사람 / 공모전 segment (52px, surface-2 track, strong-fill highlight), filter chips below (38px), then the list. Competitions: accent-tint cards with a status pill and a large Jua "D-11"; closed ones on surface-2 |
| **Social, before the assessment** | Arch, title, one line, one button (§8.9). No banner and no filter chips (2027-01-02) |
| **Messages, empty** | Scene in a `--radius-lg` card: a small arch carries a notebook and wanders slowly (15s loop). Title, one line, button "소셜에서 사람 찾기" to `/people` |
| **Messages** | One rounded card per conversation: unread on `--accent-tint` with a count, read on a quiet surface. Without a photo the circle shows a white initial on one of four fixed colors |
| **Profile** | Scene band with the special arch (200px, `--radius-lg`) that opens the type sheet (§8.14); the arch walks in place and blinks, photo circle 96px, name (`--fs-title`), counts, then board cards in two columns |
| **Assessment** | Progress bar (§8.13) under the top bar, question card with five pill answers; result as an accent card (§8.14) |
| **Profile, logged out** | What the QR code opens: logo, "로그인" at the right, scene band with the special arch (not tappable), photo and name as on Profile, role and affiliation, type name, public boards in two columns, and a fixed accent panel with one button, "내 취향 찾기". No tab bar, no counts, no links |

### 8.17 Business Card
Decided 2026-12-31. A sheet (§8.10) with one portrait card (306x500) that flips on tap,
then "링크 복사" and "공유하기". On a small screen the sheet may use the full height
(an exception to §8.10) and the card shrinks; the QR code never goes below 150px.

- **Front**: scene (§8.15) with the person's **special arch** (§8.12), never the persona arch of a board; white plate with name, role and affiliation, type name in words. Empty
  lines are left out. Email, Instagram and website are not on the card.
- **Back**: `--accent-1-fill`, one Jua sentence, the QR code on a white panel with the
  special arch standing on it. The code is dark on white in every theme so cameras can read it.

### 8.18 Swipe Pill
Decided 2027-01-02. The accent button above the tab bar while swiping (`FinishReportButton`):
"리포트 보기" on Taste, "취향 분석하기" on Discover.

- **Open**: 50px high, as wide as the tab bar, white 16px bold text, 8px above the capsule.
  The basic arch (46px, grey on dark themes) stands behind it, 28px from the left; only its
  head and eyes show over the edge. Pages reserve 58px for the pill.
- **Folded**: after about 2 seconds the pill shrinks to the right and disappears, and only the
  arch stays at the bottom right. The arch moves sideways only, never up or down.
- Pressing the arch opens the pill again; only the open pill does the action. It also opens by
  itself once when the progress bar reaches 100%.
- It stays open while it works ("취향 분석 중", "리포트 준비 중", spinner, full color), while it has
  keyboard focus, and when no card is left, because it is then the only thing to do.
- With `prefers-reduced-motion: reduce` it changes without motion.
- Arrows in button text are only for the two buttons of a card that is swiped left or right.
- The first-use guide ends in the same blue pill, "시작하기", without an arch.

---

## 9. Decisions

| Item | Decision | Note |
|---|---|---|
| Default Theme | **GitHub Light** | §1.1 ✅ |
| Theme Switching | all 4 themes stay, exposed to end users; the arch and its scene are not themed (2026-12-31) | §5, §1.5 ✅ |
| Fonts | **titles Jua, body IBM Plex Sans KR, fixed** (2026-12-31) | §2 ✅ |
| Font Switching | **removed** (2026-12-31) | §6 ✅ |
| Font-weight cap | **700** (800/900 forbidden) | §2.5 ✅ |
| Type Scale | **one 7-step scale 12/14/16/20/24/30/44, no mobile override** (2026-12-31) | §2.2 ✅ |
| Destructive color | **themed** (an appropriate red per theme) | §1.3 ✅ |
| Text hierarchy | **4 tiers retained** | §1.1 ✅ |
| iOS Safe Area | **bottom TabBar / CTA only** | §7.1 ✅ |
| Implementation | hybrid (inline + CSS variables) | §4 ✅ |
| Accent policy | **themed (CSS variables)** | §1.2 ✅ |
| Responsive | **mobile-first + desktop left-sidebar re-layout** | §7 ✅ |
| TabBar | **solid black capsule, 5 tabs with icon + label, active = accent pill** (2026-12-31) | §3.3 ✅ |
| Persona report UI | **result cards (3) → report page (single shared component), reveal motion, neutral empty/failure states** (2026-10-22) | §3.5a, `docs/decisions/2026-10-22-persona-report-redesign.md` ✅ |
| Border Radius | **by role: large card and sheet 36, photo card 24, small 16, inner 8, buttons and chips pill** (2026-12-31) | §3.1 ✅ |
| Floating circle button | **28px visual / 44px hit area / 16px icon stroke 2, one shared component** (2026-09-26); top bar 44px / 20px icon (2026-12-30) | §3.2 ✅ |
| Modal backdrop | **`--color-scrim-modal` 0.4; 0.65 family = photo overlay only** (2026-09-26) | §1.4 ✅ |
| Touch Target | **mobile 44px / desktop 32px+** | §3.2 ✅ |
| Vibe Keywords | **flat, bold, friendly, gesture-friendly; no glass, gradient or glow** (2026-12-31) | §4 ✅ |
| Theme Switcher location | **Profile → Settings → Appearance** | §5.4 ✅ |
| Theme persistence | **user account (cross-device), guests session-only** | §5.5 ✅ |
| Project Card Aspect | **4 / 5 portrait** | §8.6 ✅ |
| Project Card Border | **none — radius + shadow only** | §8.6 ✅ |
| Project Card Hover | **no effect (swipe UX)** | §8.6 ✅ |
| Project Card Text legibility | **bottom black gradient fade (front/back identical)** | §8.6 ✅ |
| Motion Tokens | **Duration 4 tiers (fast/normal/slow/flip) + Easing 2 (standard/ease-out)** | §3.5 ✅ |
| Character | **the arch replaces AI building pictures; one persona arch per report, by rule** (2026-12-31) | §8.12 ✅ |
| Loading State | **Skeleton + Spinner combination (no shimmer)** | §8.8 ✅ |
| Error / Empty | **3-tier: Empty component / Inline Error / Toast** | §8.9 ✅ |
| Sheet and dialog | **by purpose: choose, type or look = sheet from the bottom; one question = dialog in the middle** (2027-01-01) | §8.10 ✅ |
| Destructive button | **filled red, own fill token per theme** (2027-01-01) | §8.4 ✅ |
| Toast | **bottom-center · 3s · ink pill** | §8.11 ✅ |
| Discovery Interaction | **keyboard ←/→ + drag → swipe, Enter + photo click → flip** | §8.6 ✅ |
| Hover implementation | **CSS `:hover` pseudo-class only (inline JS forbidden)** | §4 ✅ |
| Korean font fallback | **Web → OS Korean → system-ui** | §2.1 ✅ |
| Design doc structure | **`DESIGN.md` is the single source of truth** | §10.1 ✅ |
| Design token location | **dedicated `tokens.css` file** | §10.2 ✅ |
| Theme/font addition process | **`tokens.css` + switcher edit + DESIGN.md update + PR design review** | §10.3 ✅ |
| Component isolation policy | **extract when used on 2+ pages (design-system granularity always)** | §10.4 ✅ |
| Aesthetics tone | **flat and bold in every theme** (2026-12-31; the light/dark tone split is gone) | §4 ✅ |
| Implementation rule | **CSS variables + Inline hybrid (external UI / CSS-in-JS libraries forbidden)** | §4 ✅ |

---

## 10. Code Structure

### 10.1 Markdown File Policy
- **`DESIGN.md` is the single source of truth.** All tokens / decisions / specs
  are recorded here.
- New decisions and changes are added only to `DESIGN.md`, via PR.
- `docs/decisions/` explains why something was decided. If it disagrees with this file,
  this file is right.

### 10.2 Design Token Location
- **A dedicated `tokens.css` file** — `frontend/src/tokens.css` holds
  `:root { --bg, --accent-*, --motion-*, ... }` plus the per-theme
  `[data-theme="..."]` override blocks.
- Separated from component styles so it owns only the token concern.
- Imported in `frontend/src/main.tsx` before `index.css`.
- A single file so cache invalidation works cleanly on change.

### 10.3 Theme Addition Process
New themes are added or removed **only via PR**. Steps:
1. **Edit `tokens.css`**: add a new `[data-theme="..."]` block (theme).
2. **Wire the switcher**: add the new option to `ThemeContext` + the Appearance
   switcher component.
3. **Update `DESIGN.md`**: sync the §1.2 table, yaml blocks, and
   descriptions.
4. **Submit a PR**: include a preview screenshot of the new option + the
   rationale.
5. **Design review**: merge only after approval from at least one design
   reviewer.
- Free-form additions are forbidden — a review step is mandatory for
  consistency and quality.

### 10.4 Component Isolation Policy
**Extraction criteria (extract into a component if ANY one applies)**
- A pattern used on 2+ pages / screens.
- A JSX block over 50 lines even if used on a single page.
- Design-system granularity (Button / Input / Card / Toast / Modal, etc.) —
  always a component.

**When keeping it inline (within a component) is appropriate**
- Short layout code used only on a single page.
- A one-off static composition.
- Page composition that sits above the design-system layer.

> Intent: balance reusability and readability. Extracting too early yields the
> wrong abstraction; too late accumulates duplication.

**Styling form per the §4 hybrid rule**: interactive components that own
`:hover` / `:focus` / `:active` get a co-located `*.module.css` (CSS Module).
Themeable values come from `tokens.css` variables. Inline styles remain only for
pure layout/positioning and runtime-dynamic values.

---

## 11. In Progress / Undecided

- [ ] Ayu Light and SynthWave '84: a look at every screen as it moves, since the mockups
      show only the light and dark GitHub themes.
- [ ] Desktop layout (§7.2): the mockups are mobile only.

---

## Usage

1. The running app (`cd frontend && npm run dev`) is the live preview of this
   design system — there is no separate preview server.
2. To change a token value, edit `frontend/src/tokens.css` and update the
   corresponding yaml block + description in this file in the same PR.
3. To add a token, add a `--key: value` line to `tokens.css` and document it
   here.
