# CycleResearcher upstream parsing and selection: deterministic recovery specification

The native-failure verdict for the 159 slots originally labeled `native_failure` is withdrawn. Upstream lets an unparsed candidate rating return an internal 0.0 and continues selecting; our v4 adapter.py, lines 266–268, added a further condition, "all 10 reviews are scorable and compatible", and raised NativeFailure, which blocked the upstream max. The existing independent audit replayed this guard of ours, so it can only prove that the original responses, requests, cache, and our run trace are consistent; it cannot establish a benchmark native-failure 0. The original proofs, raw outputs, failure records, and costs are all kept; the coordinator withdraws the classification with an explicit supersession record and does not rewrite old evidence.

This specification uniformly covers the 159 slots blocked by that guard and the 30 originally successful slots. The one other slot left incomplete by infrastructure is not mixed into the 189 fully cached slots and is not filled with a zero. B is responsible for the actual replay of all 189 slots; A is responsible for this independent source specification and 4 real samples, to avoid duplicate execution.

## Fixed sources and call boundary

The upstream commit is `8c1b253092f3f41b3efc414fb189004855bb49f8`. `DeepReviewer._parse_review` in `ai_researcher/deep_reviewer.py`, `ai_researcher/cycle_researcher.py`, `ai_researcher/utils.py`, and `Tutorial/tutorial_3.ipynb` all match the tracked files of that commit verbatim. The untracked historical `__pycache__` is kept and is not misreported as a source change.

For every slot, the following stay unchanged: the original 10 candidates, the original 10 Standard Mode reviews, reviewer_num=4, the caps of 19000 for generation / 35000 for review, Astra/xhigh, the original topic, the fixed 5 references, the candidate order, and the original complete responses and successful physical attempts. Standard4 is the combined configuration currently disclosed explicitly; it is not changed to the 3 reviewers of the tutorial demo, and we do not claim to have recovered the unpublished IS experiment configuration.

The original `CycleResearcher.generate_paper` and `DeepReviewer.evaluate` are replayed from the original complete provider responses. Every cached call must be checked against the original request's complete fields, the logical request_id, the success receipt, the complete `finish_reason=stop` response, the raw text, and usage; anything missing, unfinished, payload-mismatched, or with an adaptation error stays unknown and cannot produce a zero. Old failed physical attempts and their unknown usage are kept; successful responses do not overwrite the failure ledger. No model is called and no public research network is accessed.

The reviewer input must remain the original carrier bytes actually received at the time. The required input wrapping of the original paper carrier and the corresponding source spans are kept and checked; the reviewer user message must not be rewritten in order to adopt a different paper-parsing result. This fix only removes the role of the review-output compatibility mapping in candidate selection, together with the extra whole-pool guard.

## Single normative selection rule

1. Feed each original reviewer's complete raw text into the frozen upstream `DeepReviewer._parse_review`, without first translating it, adding labels, reformatting, extracting numbers, or using `effective_reviews.json`. The output should equal the originally saved `native_reviews.json`; any mismatch goes to adapter re-review.
2. Use the AST of the original `extract_average_rating` function in tutorial_3 cell13: first try meta_review.rating if it converts to float; otherwise take the original np.mean over the individual review.rating values that convert to float; return 0.0 when no rating can be parsed. Strictly keep upstream's exception handling, numeric conversion, and precedence; add no restrictions such as "all four must succeed", "confidence is required", or "must lie in some range".
3. Keep all 10 candidates in the original `enumerate(zip(papers, reviews))` order. Execute the AST of cell13's original assignment `best_paper = max(paper_ratings, key=lambda x: x['avg_rating'])`. Ties go to the first item in the original order; when all are 0.0, take original_index=0. Do not drop candidates with missing scores, reorder, let the compatibility parser break ties again, compare and then pick a higher-scoring variant, or regenerate.
4. Export the proposal from the original carrier that was sent to the reviewers for the selected candidate at the time, byte-identical to that carrier. The internal 0.0 is only a candidate-ranking fallback; it is not an external C/I/S or Novelty zero, nor a benchmark failure value.

This reuses the original rating function and the max selection semantics; it does not execute the notebook's display code as a whole. cell13 also reads `paper['title']` for display and prints it; some surviving original paper objects lack that key, so executing the whole cell would raise KeyError at the display step. The disclosed run adapter never used the title as a selection input. This fix does not guess titles, nor does it add the display KeyError as a slot failure.

The compatibility mapping may be recorded alongside as a diagnostic, but it takes no part in the normative parser, the ranking, the export, or the decision of whether recovery succeeded. Do not choose between the official and the compatibility results by score or quality.

## Protocol fields must be derived explicitly

The original frozen `configuration.json` contains `missing_score_policy=retain_tutorial_zero_diagnostic_but_block_selection`, which is not an upstream native rule. The original file and its SHA must not be rewritten, and the fixed selection rule must not be claimed to be identical to the old configuration. The recommended uniform derived fields are:

```json
{
  "selection_semantics_revision": "cycleresearcher-upstream-parser-tutorial-fallback-v5-20261118",
  "review_parser": "frozen_upstream_DeepReviewer._parse_review",
  "selection": "original_tutorial_3_cell13_rating_AST_then_first_max",
  "missing_score_policy": "upstream_internal_zero_then_first_max",
  "review_output_compatibility_used_for_selection": false,
  "original_configuration_sha256": "<SHA256 of the original configuration file>",
  "original_deployment_manifest_sha256": "<SHA256 of the deployment manifest of the original run or the original recovery run>",
  "old_result_sha256": "<SHA256 of the retained original canonical result>",
  "same_original_requests_and_responses": true,
  "new_model_calls": 0
}
```

The corpus version, the corpus identity, the original n10/Standard4 configuration, and the original prompts are kept. The old review-format version is kept as a historical provenance field; the new selection semantics are disclosed separately, and the old `format_compatibility_revision` must not mask the difference. The new configuration/manifest, the candidate result, the complete replay proof, and the input hash chain are written to a separate path; canonical, registry, and scoring releases are published only by the coordinator, under the lock.

## The 30 originally successful slots and score attribution

The 30 originally successful slots also run the same version as above, recording per slot the old/new selected_original_index, the complete proposal SHA, the old 10 scores and the new 10 scores, and the fallback count. A few source-level samples have already confirmed that agent-memory01 moves from original index 5 to upstream index 0, with a different proposal, while adaptive01 moves from original index 0 to 0 with byte-identical proposals. So we cannot recover only the 159 failures while keeping the old compatibility selection for the 30 successes.

When the proposal changes, the old C/I/S is kept as the history of the old proposal and cannot be carried over to the new proposal; any own five-sample Novelty panel that contains a changed proposal must also have its eligibility re-determined from the new five inputs. New scores still await the coordinator's normal independent scoring process and the unfreezing of calls; this source specification triggers no judge requests.

Even when the proposal bytes are unchanged, scores cannot be reused on the strength of the same slot number alone. If reuse is decided later, it must be shown that the complete judge input, rubric, materials, and panel are byte-identical, and a new provenance binding must be established; old results or old scores must not be overwritten directly. All old generation, review, and failure costs are kept; the extra model cost of the deterministic replay is 0.

## Independent acceptance requirements

The normative sources and the 4 real comparisons are in `source_semantics_acceptance.json`: 14 source-level checks pass, the 40 original raw reviews match the saved native parser output exactly, and the original rating AST / max-assignment AST agree with the first-max reference results. The two failure samples, one success sample whose selected candidate changes, and one success sample whose proposal bytes are preserved are all handled by the same rule.

This proof does not replace B's full-chain replay of all 20 responses for each of the 189 slots, the physical gateway/ledger continuity, or the candidate release proof, and it does not declare canonical fixed. Once full-coverage evidence exists, the coordinator publishes uniformly, updates the completion/zero-score projections, and keeps a historical note of this misattribution.
