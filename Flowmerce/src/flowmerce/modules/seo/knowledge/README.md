# Brand knowledge for Claude

Each brand folder holds the brand's own guides. Every Claude request for that brand (topic research, drafts, revisions,
Ask Claude) sends all of these files, in file-name order, as cached context. This README is not sent.

To change what Claude knows, edit or replace a file here and restart Flowmerce. Quick, per-brand changes that should not
wait for a file edit go in the **Standing instructions** box in the article editor instead.

| Brand | File | Source | Notes |
| --- | --- | --- | --- |
| cpc | 01-brand-voice.md | CPC-brand-voice.md (v0.1 draft, 2026-10-23) | Awaiting owner approval |
| cpc | 02-claims-register.md | CPC-claims-register.md (v1, 2026-10-23) | |
| cpc | 03-product-reference.md | CPC-product-reference.md (v1, 2026-10-23) | Includes internal sales figures; Claude is told never to publish them |
| cpc | 04-content-operations-plan.md | CPC Content Operations Plan (.docx, 2026-10-21), converted to text | |
| ridhi | 01-project-instructions.md | Ridhi_Claude_Project_Instructions.txt from the v1.1 package | |
| ridhi | 02-brand-voice-bible.md | Brand Voice Bible (Final).pdf (2026-10-07), transcribed to text | The PDF's links became homepage links |
| ridhi | 03-master-brief.md | Blog Agent Master Brief v1.1 | |
| ridhi | 04-block-printing-add-on.md | Brand Voice Add-On: Block Printing | |
| ridhi | 05-aeo-geo-playbook.md | SEO, AEO, GEO & AI-Discovery Playbook (2026-10-17) | Contains the AEO/GEO prompt block |

Not included: duplicate copies (`(1)`, `_1`), the older Master Brief v1.0, the `.docx` versions of files above, the zip
packages (they repeat these files), and the CPC Search Console export (Flowmerce syncs Search Console itself).

## Editorial rules for new blogs (committed)

`editorial-rules-ridhi.md` and `editorial-rules-cpc.md` sit in this folder, not in the brand folders, so they are committed and
the hosted app sends them too. They come from the owner's blog research of 2026-11-30, apply to new posts only, and are sent
after the brand's own guides. Where they disagree with an older guide on how to write an article, they win.
