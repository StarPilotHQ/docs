# StarPilot docs house style

These docs are for drivers running StarPilot on a comma device. They read them on a phone, often mid-setup, and most do not know openpilot internals. Write for that reader.

## The docs describe the present

The docs say what StarPilot does on the version the reader is running. They are not a changelog.

- Never write that something changed, was added, removed, renamed, moved, fixed or improved, and never explain why it changed. State the current behavior.
- Do not use: "now", "new", "no longer", "previously", "recently", "as of", "updated", "introduced", "used to", "coming soon", "upcoming", "in the latest release". No version numbers or dates in prose.
- When text is wrong, edit that sentence. Do not add a paragraph beside it that corrects it.
- When the code no longer supports something, delete the text that describes it. Do not leave a note that it is gone.
- One fact lives in one place. If a detail page covers it, link there instead of repeating it. Keep `usage/galaxy.md` aligned with the feature guides it summarizes.
- Pages grow only for a real new user-facing capability. A sync that adds many lines and removes none is suspect.
- If the docs already match the code, change nothing. Maintainers often document features by hand.
- Safety warnings carry over. When you rename or rewrite a section, keep its warnings about unexpected braking, acceleration, steering or disabled safety systems unless the feature itself is gone.
- Do not replace a number with one counted a different way (cars vs configurations, makes vs models). If a count looks wrong and you cannot recount it the same way, leave it and record a note.

## What belongs in the docs

- Settings, toggles, menus, Galaxy pages, on-road behavior, alerts, vehicle support, install and recovery steps, hardware.
- Not: refactors, tests, CI, logging, internal bots and ticket tooling, upstream sync plumbing, performance work a driver cannot notice.
- Upstream openpilot changes count only when a driver would notice them.
- Only write what a commit or the code shows. If you are inferring, do not write it; record a note for a human instead.

## Voice

- State the correct thing and stop. No ramp-up, no recap, no closing summary.
- Concrete first, then the mechanism: what the driver sees or does, then how it works if that matters.
- Explain with sequence and structure (steps, where to tap, what happens next), not metaphors or "imagine".
- Use "is", not "serves as", "stands as", "functions as".
- No promotional words: robust, seamless, powerful, intuitive, streamlined, comprehensive, effortless, cutting-edge.
- No AI vocabulary: leverage, crucial, pivotal, delve, ensure (stacked), navigate (unless literal), underscore, highlight.
- No filler: "in order to" is "to", "due to the fact that" is "because", "has the ability to" is "can".
- No "not only X but also Y", no padding a list to three items, no trailing "-ing" clauses that add fake depth.
- Never predict the reader's reaction ("you'll love", "as you know").
- No em dashes. Use a comma, period, colon or parentheses.

## Match the page

- Keep the page's existing heading levels, tone and structure.
- Callouts use the existing syntax: `> [!WARNING] Title`, `> [!TIP]`, `> [!NOTE]`.
- UI labels are bold and spelled exactly as on screen: **Toggle backup**, **Manage**.
- Collapsed Galaxy examples use `??? example "See this in Galaxy: ..."`. Never add, move or edit images. Text that names the on-screen label and where to tap is enough; most changes need no new image.
- Front matter `title` and `description` must stay accurate for the page. Keep URLs and the navigation stable.
- Relative links between pages use the existing style, e.g. `[Galaxy](./galaxy.md)`.
