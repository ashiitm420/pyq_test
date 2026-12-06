# Step-by-step solution diagrams (pyq-solutions v2)

Solutions can now carry an optional `output.visual`: a list of steps, each with a
title, a short explanation and a Mermaid diagram (graph search, game trees,
AO*, Rete, goal stack, planning graph, CSP diagrams…). Students see a
highlighted **"📊 Step-by-step diagram · N steps"** button right where
Correct / Incorrect is shown (practice feedback and result review), above the
written solution. Opening it lists every step top to bottom (scroll, no
Previous/Next), with step chips to jump, a green **Final answer** card for the
last step, a colour legend, OPEN/QUEUE-style chips, short note boxes inside the
diagrams, dark-mode colours and **tap-to-zoom** (full screen, pinch / wheel /
drag, Esc to close). Diagrams are drawn one at a time as they scroll into view;
Mermaid and the paper's diagram file start downloading when the student
hovers, touches or focuses the button.

v1 files keep working unchanged. The written solution is always complete on its
own; the diagram is an extra.

## How it stays cheap on the free tiers

| Resource | What happens |
|---|---|
| Supabase | `ai_solution` gains two tiny columns (`visual_path` ~90 bytes, `visual_steps`). Diagram code is **never** stored in or read from the database. |
| R2 storage | One gzip file per imported paper: `pyq/solution-visuals/<sha256>.json.gz`, ~10 KB for a paper with 16 diagrams (≈ 8 MB for 800 papers). Replaced files are deleted, so each paper keeps only its current file. |
| Render RAM / CPU | Nothing is rendered or cached on the server. The in-memory paper solution cache only holds the file name and step count. |
| Render bandwidth | Diagram files are read straight from R2 when the bucket allows cross-origin GETs (see below); otherwise a proxy route forwards the stored gzip bytes (~10 KB per paper, browser-cached for a year). Mermaid is loaded from jsDelivr, not Render. |
| Student download | Nothing until the button is pressed. Then: the paper's diagram file once (~10 KB) and Mermaid once (~240 KB gzip, browser-cached). The exam/review bundles do not include Mermaid; the diagram component is a 2.5 KB lazy chunk. |

## One-time setup

1. **Deploy** as usual. The migration `b7c4e1d20014` adds the two nullable
   columns (metadata-only on PostgreSQL, no table rewrite).
2. **Optional but recommended — R2 CORS** (makes diagram downloads skip Render
   entirely). Cloudflare Dashboard → R2 → bucket `pyq-pdfs` → Settings → CORS
   policy → add:

   ```json
   [
     {
       "AllowedOrigins": ["https://www.mauryahub.in", "https://mauryahub.in"],
       "AllowedMethods": ["GET"],
       "AllowedHeaders": [],
       "MaxAgeSeconds": 86400
     }
   ]
   ```

   Without this rule everything still works through the proxy route.
3. Environment (optional): `SOLUTION_VISUALS_DIRECT=0` turns off signed R2
   links and always uses the proxy route. Default `1`.

## Importing

Admin → Solutions → **Bundled solutions**: paste or upload a
`pyq-solutions-bundle-v2` file (v1 still accepted). The preview shows
"N with step-by-step diagrams" per paper and "K-step diagram" per question.
Exported bundles now ask for v2 and include the visual rules
(`tools/ai-worker/SOLUTION_VISUAL_RULES.txt`).

Validation on import (rejects the whole paper with a clear message):

* 1–15 steps, title ≤ 160, text ≤ 1500 (no HTML), diagram code ≤ 20 000 chars,
  whole visual ≤ 200 KB, ≤ 10 legend items with hex colours, ≤ 6 lists.
* Diagram types: flowchart / graph, block-beta, stateDiagram-v2, sequenceDiagram.
* Rejected inside diagrams: `%%{init}%%`, `click`, `javascript:`, inline event
  handlers, `<script>`, `<img>`, `<iframe>`, `<a>`, `<style>`, `<svg>` and
  similar tags. Mermaid also runs with `securityLevel: 'strict'`.

## Behaviour details

* Editing a question changes its version; the stale solution and its diagram
  disappear for students until a new solution is imported (same rule as text).
* Re-importing an identical file reuses the same immutable R2 object.
* Importing a v1 solution over a v2 one clears the diagram and deletes the
  unreferenced file.
* CSP: the SPA shell allows `https://cdn.jsdelivr.net` in `script-src` (pinned
  `mermaid@11.17.2`) and the R2 API origin in `connect-src`. No
  `unsafe-eval`, no inline scripts.

## Endpoints

* `GET /api/papers/<id>/solution-visuals` → `{files:[{url?, fallback}]}`
  (reads the in-memory solution cache; `private, max-age=300`).
* `GET /api/papers/<id>/solution-visual-files/<sha256>.json.gz` → proxy
  fallback; serves only files referenced by that paper's current published
  solutions; `public, max-age=31536000, immutable`.

## Not included yet

Server-rendered public study pages (`/study/papers/<id>`) still show the text
solution only.
