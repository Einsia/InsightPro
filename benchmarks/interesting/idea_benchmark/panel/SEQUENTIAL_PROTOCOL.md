# Independent Multi-Model Sequential Panel v1

This protocol is a new experiment; it does not replace the default frozen set of 135 items and does not reuse old panel or single-card scores.

## Implemented Flow

```mermaid
flowchart TD
  A[Fixed anonymous cards and a shared order] --> B[Astra independent judge]
  A --> C[Opus independent judge]
  B --> D[Own pre-reading of cards 1-5: notes only]
  C --> E[Own pre-reading of cards 1-5: notes only]
  D --> F[Own pre-reading of cards 6-10: notes only]
  E --> G[Own pre-reading of cards 6-10: notes only]
  F --> H[From card 11: formal scoring in batches of 5]
  G --> I[From card 11: formal scoring in batches of 5]
  H --> J[At most 1 previously scored card revised per batch, may revise none]
  I --> K[At most 1 previously scored card revised per batch, may revise none]
  J --> L[Continue with later batches, then finally backfill the first 10 cards in two batches]
  K --> M[Continue with later batches, then finally backfill the first 10 cards in two batches]
  L --> N[All independent scores and revision histories saved]
  M --> N
  N --> O[Final scores shown side by side, mean computed only when both numeric scores exist]
```

- Each judge has only one round; the multiple calls are stages within this round. The two judges may run in parallel; the stages of one judge run strictly in series.
- The first 10 cards are not scored or ranked; a tail batch of fewer than 5 cards is still one scoring loop.
- After the later new cards are scored, cards 1–5 and 6–10 are backfilled; each of these two batches also allows revising at most 1 previously scored card. The run ends directly after the last batch.
- An earlier card can be revised again by different loops; one loop cannot revise two cards, nor can it revise a card that was just scored for the first time.
- First scorings must meet the final delivery standard and cannot rely on later revisions. Revisions are not required, there are no ranking quotas, and no distribution is forced.
- A revision must submit the complete eight-dimension assessment, the bias of the old judgment, the triggering cards in the current loop, and verbatim original-text evidence from the revised card. At least one dimension's score must actually change; the program recomputes the total.
- "Strictly fair" and "do not secretly score pre-read cards" are semantic requirements in the prompt; the program cannot verify internal reasoning the model does not output. The program enforces that pre-reading submits no assessment/revision and that notes contain no extra score field, but it does not claim to prove that all written reasons are fair.

## Context and Independence

Each request opens a new session and explicitly replays all of that judge's own reading notes, scale notes, scoring ledger and revision history, as well as the original texts of the cards already seen. The current batch has complete original texts; future cards are not provided. There is no implicit continuation of native sessions and no memory shared across judges.

Judges see only anonymous cards, the task context, domain, constraints, any existing reference material and their own state; the system mapping is used only for reporting. Tools/internet are prohibited: an Astra response containing tool calls is rejected, and the Opus CLI uses empty tool and empty MCP configurations.

Astra requests gpt-6-astra/high; Opus requests claude-opus-5-5/high. Model names are the requested identities and do not independently guarantee the upstream implementation behind the gateway. The model list is written into the frozen configuration, and degrading to two instances of the same model is prohibited.

As cards accumulate, the complete original texts and ledger enlarge the request body; v1 does not silently truncate or automatically summarize away earlier cards. If the context is exceeded or the gateway fails, the run stops at the current stage without fabricating scores. A separate context budget must be designed before scaling to large batches.

## Time, Failure and Recovery

Each pre-reading stage has 45 minutes; each scoring/backfill stage has 90 minutes; 35 seconds are reserved for CLI exit/cleanup. This is a local stage budget and does not guarantee that the external gateway allows equally long connections; Opus keeps the existing transport adapter, whose internal API request timeout is still 15 minutes, so it may fail earlier.

Each execution makes at most one new attempt per incomplete stage, with no automatic failure loop. A failure does not advance the ledger; a stage is accepted only after it passes validation as a whole. Only an explicit `--retry-failed` allows another attempt at a historically failed stage. A detected running attempt whose exit has not been verified blocks resumption. Successful stages are reused with their context hashes re-verified; successful scores cannot be overwritten by resampling.

accepted.json is the stage commit record, and state.json can be rebuilt from all commits in order; an interruption between the commit and the state write can also be recovered. Each judge reads only its own stage records. The report contains first scores, final scores and all revision records, with no scores from old protocols mixed in.

## Pilot Batch and Usage

The default is 30 cards, 6 shared tasks × 5 systems: 028, 032, 001, 007, 010, 017. The old pilot tasks 028/032 are kept, and 4 tasks from different fields are added. Task selection does not use score rankings; the source is material from the 22 shared tasks of the five frozen groups, so it is a successful shared subset and does not represent the complete generation success rate.

The first 10 cards are all five systems' cards for 028/032, shuffled with a fixed seed; the remaining 20 cards are shuffled separately with a fixed seed. Both models use exactly the same order. The first 10 cards still cover only two tasks, which may affect the scale; it cannot be claimed that there is no order or domain anchoring bias.

With 30 cards, each judge makes 8 stage calls (2 pre-reading + 4 new-card scoring + 2 backfill); the two models plan 16 calls and 60 final assessments; failure retries are counted separately, and this is not a cost estimate.

```bash
# Prepare only the material and an empty report; does not call models
python3 -m idea_benchmark.panel.sequential prepare
# Actually call both models; confirm credentials/quota are available before running
python3 -m idea_benchmark.panel.sequential run
# Run only the specified judge
python3 -m idea_benchmark.panel.sequential run --judge opus
# Explicitly retry failed stages, once per stage
python3 -m idea_benchmark.panel.sequential run --judge opus --retry-failed
# Regenerate the report only, without calling models
python3 -m idea_benchmark.panel.sequential report
# Offline behavioral tests
python3 -m unittest idea_benchmark.panel.test_sequential -v
```

For other material, use `prepare --out new_directory --source source_directory --tasks ...`, with at least three tasks that have all five systems; old frozen directories refuse to be overwritten. Source inputs/body text are hash-checked; the protocol prompt, model configuration, order, cards and code hashes are frozen and re-verified before execution.

## Statistical Interpretation

The seven-dimension total keeps the pilot weights N .25, P .10, I .15, S .25, F .10, E .10, C .05; Interesting is independent. If any weighted dimension is unassessable, the total is unassessable. A two-judge mean is given only when both have numeric scores; missing items are not filled with zero. The mean does not represent consensus, and agreement across models does not mean scientific correctness.

No new single-card review queue is added; the old single-card control stays where it is. The new protocol changes model/effort/material scale, so differences from old single-card scores cannot be attributed directly to the sequential panel. A rigorous method comparison should use a separate single-card group with the same model, the same material and the same effort.
