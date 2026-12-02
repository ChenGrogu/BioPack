# BioPack 0.8.5.dev9: language and figure readability

2026-12-01. This is a presentation update over the dev8 scientific workbench.

Both `/workbench.html` and the original console default to English. The header has
English / 中文 buttons; the preference persists locally across both clients and reloads.
Switching does not change user text, selected files, semantic JSON or submitted jobs.
Source descriptions, model replies and raw logs remain in their original language.
The method panel shows a short image digest; its full value is available on hover
and in the versioned record. Export rows show filenames with full paths on hover.

## Verification

- Full engineering suite: **1,016 passed, 2 skipped**. An initial run exposed a test
  fixture's platform-default GBK decoding. It now reads UTF-8 explicitly; its
  scientific inputs and assertions are unchanged. The initial failure is retained.
- Independent wheel installation: **735 installed entries** verified against the
  wheel; current static assets match. Catalogue check passed: 40 initial families,
  22 extension families, 95 profiles; **0 fully validated catalogue profiles**.
- Actual browser checks passed for the project workbench and all eight console views,
  language persistence, user-content preservation, file selections, dynamic data-form
  labels, unsaved model settings, mobile width and no submission on language changes.
- Figure 2 was captured using the independently installed dev9 wheel and a separate
  copy of the completed dev8 recent-case state. No scientific worker was started.
  The same project and job identify every screenshot. A port conflict and an early
  connection-file startup race were recorded before the successful browser pass.
- Scientific adapters, execution transport, interfaces, reference programs, input
  tables and tolerances were not changed. No new Docker/SIF analysis is attributed
  to this UI release. Prior dev8 runtime evidence remains separately identified.

Wheel SHA256: `462c39e2d67768711aa69754ccd6cf421a67ac56548d9dfc53cc1a375cb6a174`.
Current evidence is indexed in `results/workbench-ui-20261201/acceptance.json`.

## Install and use

Install the supplied wheel in a clean environment with its `web,agent` extras, or
use the existing project installer. Start a separate state directory and unused port
to try this version without interrupting an older service:

```bash
python -m pip install "biopack_rna_atac-0.8.5.dev9-py3-none-any.whl[web,agent]"
biopack web --port 8792 --state-dir ./biopack-state --connection-file ./connection.json --open
```

Open the project workbench from the console. First-time users see English; 中文 changes
the application labels. The standard launcher may reconnect to an older running
service, so a new source checkout alone does not replace that process. Existing
services and job databases were deliberately retained during this revision. Port
8792 is an example; choose another if occupied. Keep connection.json private.

## Manuscript figures

At 183 mm width, Figure 1 uses vector text at least 9.5 pt, Figure 2 uses native English
UI text at least 9.5 pt, and Figure 3 uses text at least 9 pt. Uppercase panels and Arial
are retained. TIFF exports are 600 dpi; SVG and PDF remain available for editing and
review. Figure 1 retains the approved framework, with a readable vector re-layout.
Figure 3 plot data and comparisons are unchanged. Captions explicitly distinguish
the dev9 presentation from the dev8 execution. No new methods or success-rate claims
were added.
