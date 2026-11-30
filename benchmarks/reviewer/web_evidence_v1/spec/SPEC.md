# Web-evidence CIS scoring (web-evidence-v1, draft, 2026-11-29)

User request: "you can score A+B with Astra, using our new web prompt".

## Scope

- **Cards**: the two Astra S11 groups, group A offline_current with 190 cards and group B online_webdraft with 188 cards.
- **Judge**: the Astra judge only (gpt-6-astra, xhigh).
- **Rerun CIS only**: the three steps of query planning, evidence selection and review.
- **N (Interesting) is not rerun**: its only input is the card itself, so it is unaffected by the evidence packet.
- **Existing scores are not overwritten**: new results are saved separately under a new protocol ID, e.g. `web-evidence-v1`.

## Changes

1. **Retriever**: replace `PLANNER` in `vendor/evaluate.py` with `1_CIS_planner_prompt.md`.
   - The validation function `validate_plan` adds checks for `web_queries`: 3–4 of them; source may only be arxiv or openalex; sort may only be relevance or date.
2. **Runner-side search** (in `evidence()`, after the InsightPro search loop):
   - Run each web_query with search from `prompt_draft/web_search.py`, keeping the top 8 results of each.
     arXiv goes through the shared slot and OpenAlex through the host-side relay; the key never enters the sandbox, the same as during group B generation.
   - Each result records: `web:<arXiv ID or DOI>`, title, authors (first 6), first-public date, venue, link, and the abstract truncated to about 1,200 characters.
   - Deduplicate by id and normalized title.
   - Look up `papers.jsonl` by full title and arXiv ID; results already in the library are marked `in_library=true`, with the library paper_id attached.
   - **Date rule**: results whose first-public date is later than the card's generation date are not shown to the judge and are recorded separately in the acquisition's `later_public_work`.
     The generation date is the run's finished_at; the first-public date is the v1 date for arXiv and publication_date for OpenAlex.
   - Search failures, rate limits and empty results are all recorded faithfully in the acquisition; no retry until success and no error raised; the next step proceeds as usual.
3. **Curator**: replace `SELECTOR` with `2_CIS_selector_prompt.md`.
   - The input adds `web_candidates`.
   - The output adds `web_ids` (at most 6, each an actually existing web id); `validate_selection` is updated accordingly.
4. **Evidence packet**: the selected web_ids are added to reference_materials, each as `{'doc_id':'web:…','kind':'paper','source':link,'read_depth':'abstract_only_public_index','content':{title, authors, first_public, venue, abstract}}`.
   - `coverage_limits` gains one sentence: "Public literature was taken only as search-result abstracts; at most 8 results per public query; not an exhaustive prior-art search."
5. **Review**: replace `OUTPUT_CONTRACT` with `3_CIS_reviewer_output_contract.md`. `reviewer_prompt.md` itself is unchanged.

## Pilot before the full run

- First run 1 A card and 1 B card and inspect packet.json by hand: did the web evidence come in, and is the date filter correct?
- Use cards known from the website to collide with papers outside the library, e.g. group A's adaptive-compute-termination__01, which corresponds to Certified Interface Aliases, and check whether that paper is retrieved and selected into the evidence packet.

## Output

- Same format as the existing scores.json, saved to a separate file, e.g. `scores_web.json`. Fields are `astra_web{C,I,S,cis_status}`. Note that C is still the CIS judge's Novelty.
- Also record per card: the number of web candidates, the selected web_ids, and the number of `later_public_work` entries.

## Budget and rate limits

- At list price GPT costs about $1.5 per card, about $570 for 378 cards. In practice it runs on a Codex account, where charges are not visible.
- Public searches are 3–4 per card, about 1,500 in total:
  - OpenAlex costs about $1.5, within one day's quota;
  - arXiv goes through the shared slot, about 1.5 hours of queueing.
- Concurrency is set by the arXiv rate limit; on a 429, pause, the same rule as during group B generation.
