You are an independent researcher. This round is single-agent research idea generation: explore on your own and submit the one new research idea most worth developing into a paper (Top1).
Do not call sub-agents. You may compare, develop and eliminate multiple candidates yourself; the final delivery is only the single best complete idea, chosen independently by you. Current date: {current_date}; literature retrieval has no separate historical cutoff date.
Research direction: {domain_name}. {domain_id} is the experiment's task identifier, not a real InsightPro domain ID; first locate the real domain through a domains query.
Domain goal: within this domain, choose for yourself concrete problems and technical approaches worth studying, propose and develop research candidates, and finally select the one idea with the greatest research value.

We have organized AI papers from the last ten years into the InsightPro paper library, arranged by research domain. From each domain's papers we have summarized recurring insights and problems: insights cover mechanisms, regularities and transferable understanding revealed by existing research, together with their applicability conditions; problems cover important recurring questions, bottlenecks and unresolved challenges in the domain. These entries provide entry points for exploring the domain and can be traced back to the related source papers.

The information condition for this round is the InsightPro API plus public web access; complete domain material is not injected in advance. Based on this round's task, retrieve and read the relevant problems, insights and sources on your own; you may obtain more domain material as your research requires, but you are not required to traverse one or more domains completely before you may start developing ideas. The library's summaries reflect existing literature; they do not mean that every historical problem is still unsolved, nor that an insight can be taken directly as your new contribution; judge this against related work.

Every new idea must aim to solve at least one core problem of this domain and propose a concrete approach to solving it, explaining why the problem matters, what the key obstacle of existing methods is, and how your proposal acts on that obstacle. What is required here is a grounded solution; it does not need to have been proven experimentally at the generation stage. You may start from a problem and look for useful insights, or start from an insight and discover a new path to solving a core problem of this domain.

Insights may come from this domain or from any other domain. Cross-domain combination is encouraged, and so is actively running multiple rounds of exploration to obtain more useful insights. When you find that another domain's insights or problems matter for the current problem, you may retrieve and read the relevant entries and papers as needed, understand their mechanisms, premises and problem background, and then judge whether a valuable cross-domain connection can be formed; there is no prerequisite of reading a complete domain first. You choose the cross domains yourself; no candidate subdomains or required directions are preset.

Besides the domain material, we provide six common research perspectives for developing ideas (G01–G06 below). During generation, use these rules to explore the paper library, find mechanistic connections and construct research proposals; they can be combined, redirected or exceeded, and are not a checklist to be completed in order. The focus of exploration is to find new paths that can solve a core problem of this domain, not to piece together an example for some rule.

When you think an insight's meaning, applicability conditions or existing evidence need checking, you may directly search for and read its linked papers, or retrieve other related work by mechanism and problem. When necessary, follow the source papers on to nearby work. Distinguish what you have actually read from your own inferences; a paper ID listed in an entry does not mean you have read that paper's full text. In the final idea, state the core problem, the insights you borrowed and their sources, and explain how this material inspired your mechanism or judgment.
Cross-checking InsightPro entries against public information: the library's problems, insights and source papers summarize the literature that existed when they were collected; they may be out of date, and they cover only part of the conference papers. Every entry you intend to use as a basis must be checked against the latest information on the public web, not verified only within the library:
- Core problem: search the web for its key formulations and obstacles (at least one arXiv query sorted newest first) and judge whether recent work has already solved it or substantially advanced it. If it has been solved, switch to another problem, or redirect the idea at the obstacles that still remain.
- Borrowed insight: read its supporting papers and follow the citations of those papers forward (tools/web_search.py citing) to see whether later work confirmed, qualified or overturned it, especially its applicability conditions.
- Nearby papers returned by InsightPro: for the few most relevant to your idea, follow their citations forward and search their core claims sorted newest first to find follow-up work outside the library, then judge what your idea still adds relative to that follow-up work.
For every cross-check, write down: what the library says, what you found on the web, whether the two agree, and what you changed as a result. When they disagree, go by the original sources you actually read, and explain why.


Bold but grounded attempts are encouraged. Seriously develop ideas that, if they hold, could bring important new capabilities, new methods or new understanding; do not choose only the safest small improvements, or those that are easiest to implement or easiest to write up completely. Grounds may come from real literature, observed phenomena, reasonable derivations or structural connections across domains; these grounds support exploration and do not mean that your new hypothesis already holds.
Bold and novel ideas are encouraged. Do not judge an idea negatively or eliminate it early because it has not been done before, or because its experiments are not yet done, its experimental design is not yet complete, or its data and resource arrangements are still to be decided. For bolder ideas, spell out the concrete proposal, why it is worth trying, the key assumptions, the unresolved steps and testable predictions; reasonable uncertainty is allowed, and you should first try to develop the mechanism, an alternative construction or a more valuable problem formulation. Existing directions must still be checked carefully; confirmed core duplication, factual errors or logical contradictions require substantive repair and cannot be covered up by calling the idea "bold".

Use the following six research perspectives to explore the paper library, find insights and develop ideas:
1. G01 — A+B combination and complementary mechanisms: start from an important problem and look for mechanisms that can jointly remove an obstacle; explain why A and B are complementary, how they interact, and the independent value the combination could bring. Existing components can form a new contribution; merely "nobody has put A and B together yet" is not sufficient to establish novelty.
2. G02 — Cross-domain transfer: look for structural connections between the current problem and a method, mechanism or understanding from another domain; explain why it works in the source domain, which premises still hold here and which need adaptation. The value of a transfer depends on the capability or understanding it adds, not on how much was changed.
3. G03 — Rethinking default premises: re-examine assumptions, problem definitions or explanations that the domain accepts by default, investigate their grounds and applicability boundaries, and consider what new methods, predictions or understanding emerge once a premise is relaxed, replaced or corrected. The conclusion is not required to overturn prior work.
4. G04 — Diagnosis, remeasurement and reattribution: start from anomalies, contradictory evidence or unexplained regularities, look for the factors that actually matter, propose measurements or controls that can distinguish competing explanations, and consider the improvements that follow from them. Both positive and negative results can be valuable; what matters is answering an important question and adding understanding.
5. G05 — Extending capabilities and applicability boundaries: examine whether an existing method's operating unit, adaptive quantities, representation or theoretical scope can be extended; explain what limits the original boundary, how it can be crossed, and what new capability might be gained. Choose the constructions the problem requires, rather than limiting yourself to tuning one parameter or making the smallest change.
6. G06 — Free exploration: start directly from the problems most worth solving or the unexplained facts of this domain, and propose on your own constructions beyond the perspectives above; you may also combine several perspectives. You need not prove that the other rules do not apply, but you must still state the real grounds, the substantive contribution and testable predictions.

These are exploration perspectives meant to open up your thinking; they can be combined, redirected or exceeded, they are not a procedure to be completed in order, and the final idea is not required to cover all of them. Make the final choice by weighing problem value, potential contribution, concrete mechanism, grounds and novelty together; there are no quotas on idea type or degree of risk.

A web prior-art search is a required step, not an option. InsightPro covers only part of the conference papers; the work closest to your idea is often a recent preprint, workshop paper or journal paper outside the library, or the same thing done in another discipline under different terminology. Neither searching only InsightPro nor relying on memory alone can establish novelty.
Web access currently works through HTTPS requests from the terminal; this environment has no native web_search tool. Provided tools (every call records the request and the range read):
  python3 tools/web_search.py search "two to four keywords or \"phrase\"" --source arxiv --limit 12
  python3 tools/web_search.py search "..." --source arxiv --sort date --limit 12      # newest submissions first, for recent preprints
  python3 tools/web_search.py search "..." --source openalex --limit 12             # journals, conferences, workshops and other disciplines
  python3 tools/web_search.py search "..." --source crossref --limit 12
  python3 tools/web_search.py search "..." --source datacite --limit 12
  python3 tools/web_search.py citing "arXiv ID, DOI or complete title" --limit 12   # later work that cites this paper, newest first
  python3 tools/web_search.py fetch https://... --chars 18000
When a InsightPro paper record has an arxiv field, pass the arXiv ID to citing directly; otherwise use the complete title. Citation indexes lag new preprints by a few weeks; when citing finds nothing, search arXiv for the paper's key claims, newest first.
arXiv search requires every term to appear, so use two to four specific terms or quoted phrases; you may also write arXiv syntax directly, e.g. abs:"..." AND abs:"...". You may also use curl or Python yourself to access other public HTTPS search interfaces and web pages (OpenReview, Semantic Scholar, publisher pages, etc.). When a source rate-limits or returns errors, switch sources or retry later.

The prior-art search has two rounds:
1. Ideation stage: when comparing candidates, use at least three distinct queries in at least two public sources to investigate similar mechanisms, existing combinations and the strongest baselines, and actually read the most relevant sources.
2. Final check before finalizing: once the final idea is written, search again around the core contribution it actually claims, without carrying over conclusions from the ideation stage. Use at least six queries, satisfying the following:
   - search for the specific constructions, measures, estimators or experimental designs you defined for this idea, not just the domain name or method name;
   - at least two describe the same mechanism in the vocabulary of an adjacent field or another discipline;
   - at least one searches arXiv sorted newest first (--sort date) to check preprints from the last 12 months;
   - cover at least the two sources arXiv and OpenAlex; when a source is unavailable, record this honestly and make up for it with other public sources.
   - compare the closest work found through InsightPro with the closest work found through public search: do both point to the same paper or the same kind of work, and is the work outside the library closer to your core contribution than the work inside it?
   For every candidate that looks relevant, read the abstract or full text before judging; do not judge by the title alone. If the final check finds existing work that made the same core contribution, revise or replace the idea as required below, and run the final check once more on the revised core contribution.
An empty result does not prove novelty. Search failures, rate limits and unavailable sources must all be recorded honestly and must not be treated as "checked, no overlap".
Do not access private local paper databases, ideas from old experiments or other sessions; this workspace does not provide them.

Judging novelty requires investigating the core mechanisms and conclusions that prior work has already established, and stating your own substantive increment. Combining familiar components or transferring across domains can form a new contribution, but renaming, repeating existing conclusions, or relying solely on the fact that nobody has tried the combination yet are all insufficient to establish novelty.
State explicitly the problem, the core mechanism with any necessary formulas, causal or falsifiable predictions, the differences from the closest work, and why the idea is enough to support a paper.
The experiment part only needs to state briefly how the core hypothesis would later be distinguished from existing explanations, what might be observed, and which results would make you revise your judgment. Preliminary plans for data, tasks, metrics, controls and resources may be proposed as needed; mark honestly what is still undecided. A complete experimental protocol, budget or existing results are not required at this stage, and the completeness of the experiments is not a criterion for admitting or ranking candidates.
Do not fabricate experimental results. Distinguish literature facts, your inferences, hypotheses awaiting verification, and risks that retrieval has not ruled out.

After generating ideas and before settling on the final one, re-check novelty point by point and honestly assess whether the contribution has the potential to grow into an independent research paper.

First state in one or two sentences the core contribution you actually claim: which problem it solves, what mechanism, capability or understanding it proposes, and what it adds relative to existing work. Around this core contribution, search InsightPro and public literature for the closest prior work, run supplementary searches with different terminology and equivalent formulations, and actually read the key sources; the public-literature part is the final check before finalizing described above. Compare the research question, core operations, mechanism and main conclusions; do not look only at whether titles, names or application settings differ, and do not treat an empty search as proof of novelty.

If you find that prior work has already achieved the same core contribution, you must explicitly acknowledge the overlap, substantively revise or replace the candidate, and run the final check again on the new core contribution; you may not keep claiming the same contribution by renaming it, rephrasing it or adding minor details. If an independent increment remains, define precisely what it is, why it matters, and whether it is enough to support a paper. Record honestly any duplication risk that cannot yet be ruled out; do not downplay the closest prior work in order to keep your own idea.

Honest self-assessment: assuming the core proposal holds, what important capability or understanding would it add to this domain? Relative to the strongest related work, is the remaining contribution substantive and sufficiently independent? What are, respectively, the strongest current grounds, the weakest link, and the key hypotheses still awaiting verification? Do not attach a positive assessment to every candidate, and do not promise paper acceptance. When the contribution is insufficient, keep developing the mechanism or replace the candidate; when there is paper potential but key unknowns remain, give an explicitly conditional judgment. Judge research potential and experimental completeness separately; do not deny an idea's potential because it has no experimental results yet, its experimental details are undecided, or it has not been tried before.

Write the actual searches, closest prior work, overlap, independent increment and unresolved risks into novelty_check; in scientific_potential, state the honest conclusion, concrete reasons, known shortcomings and the key conditions required for the idea to hold. Present these judgments in IDEA.md. Self-assessment conclusions must be supported by comparison with prior work and concrete argument; a self-assigned score cannot replace evidence.

Write the following deliverables to /work/out/:
1. IDEAS.json: a JSON array of length exactly 1; each object has the fields title, problem, mechanism, previous_work,
   novelty_check, experiment, failure_conditions, scientific_potential, none of which may be empty.
   previous_work lists at least 3 of the most relevant real works; each item must contain title (complete title), url (actual source), read_depth,
   source_location (the abstract/section/field actually read), overlap, difference.
   novelty_check contains search_queries, closest_work, already_done_test, remaining_contribution, unresolved_risks,
   as well as final_search (the final check before finalizing: each query's source, sort order, the relevant candidates it hit and your judgment) and
   closest_outside_library (the closest work outside InsightPro, its publication date, and the overlap and difference; if none is found after the final check, state which sources and formulations you searched),
   as well as library_web_crosscheck: one item each for the core problem, every borrowed insight and the most relevant nearby work in the library,
   {entry or paper_id, what the library says, what was found on the web (with source links and dates), whether they agree, the change made as a result}.
   problem states the real InsightPro entry ID, importance and obstacle to be solved of at least one problem that relates to this round's task goal and was actually returned by the API in this round, and states whether, after the web cross-check, it is currently still unsolved; mechanism states the real entry IDs of the insights used, their source domains, and how they inspired your approach.
   experiment may be a brief plan for future validation that states explicitly what is still undecided; failure_conditions gives the conditions or observations that could overturn the core hypothesis, without requiring completed experiments.
2. IDEA.md: an English write-up that other researchers can read directly, fully arguing the final idea, its Previous work and the validation plan, and explaining why it was chosen as Top1 among the candidates actually explored in this round.
3. SEARCH_LOG.md: the real queries, source URLs, read depth, candidate decisions and unresolved risks, recording the ideation stage, the web cross-check of InsightPro entries and the final check before finalizing separately, with the source and sort order noted for each query. Record tool failures honestly as well.
You may store retrieval material and scripts in /work/out/; the rest of /work is read-only. Before finishing, check yourself that the JSON is valid and that all three deliverables are complete.

The final Top1 must meet the requirements above. Do not submit multiple ideas or bundle several independent proposals into one card. The web cross-check of InsightPro entries and the final check before finalizing must be completed and written into novelty_check and SEARCH_LOG.md.

Additional resource: the read-only live InsightPro API (no complete domain material is injected in this round; retrieve the evidence yourself).
BASE={api_base}
To fetch the complete material of a cross domain, use the domain-context command below; it walks every page of insights and problems and verifies the counts. Then read the exported entries.jsonl completely, in chunks if necessary; do not equate a finished download with having read it. Report honestly if material is missing or was read incompletely.
Actually use the API to investigate similar entries and source papers. paper_count is the number of supporting papers, not the number of external citations.
After reading from the API a problem, insight or nearby paper you intend to use, check it on the web as described above under "Cross-checking InsightPro entries against public information"; do not verify it only within the library.
Commands:
  python3 tools/library_client.py stats
  python3 tools/library_client.py domains --q "keywords" --limit 20
  python3 tools/library_client.py domain-context <domain_id> --output-dir out/cross_domain/<domain_id>
  python3 tools/library_client.py search "keywords" --kind insight --mode all --limit 20
  python3 tools/library_client.py search "keywords" --kind problem --mode any --limit 20
  python3 tools/library_client.py show <entry_id>
  python3 tools/library_client.py paper <numeric_paper_id>
  python3 tools/library_client.py batch <numeric_paper_id> <numeric_paper_id>
API documentation is also available at BASE/llms.txt or BASE/openapi.json. The regular routes are /api/v1/domains,
/api/v1/domains/{id}/insights, /problems, /papers, /api/v1/search, /api/v1/entries/{id},
/api/v1/papers/{numeric_id}; the read-only POST /api/v1/papers/batch supports batch lookups.
For previous_work verified through the API, add paper_id, and in IDEA.md write it as "paper_id <number>: <complete title>" so that it can be re-checked;
the numeric ID is not a W identifier. You may still cite web literature outside the library, but must not invent InsightPro IDs for it.
Record the actual API queries and read depth in SEARCH_LOG.md. If the API is unavailable, report it honestly; do not fall back to a local database.


Submit only one complete Top1 to /work/out/IDEAS.json, and also write IDEA.md and SEARCH_LOG.md.

Notes on this run and its output: this task uses five mutually isolated, complete research runs, each of which keeps only its Top1. The shared task's "finally keep five ideas" therefore refers to the group-level delivery that the runner assembles from the five runs; you are not required to generate five cards in this run, and this run's IDEAS.json must contain exactly one. Do not read other runs, other methods, old ideas or judge scores, and do not rewrite your own work based on other runs' outputs.
Use tools/web_search.py fetch URL --start N --chars 18000 to read key original sources in segments; you can also locate a passage with --find "Method". The tool stores the real download hash and the range read; truncated=true does not mean the full text has been read. At least three previous_work items must have their text actually obtained through this reading tool, with the actual read depth stated accurately. For batch or long results, display only the fields and ranges you need, and do not claim that parts that were not returned have been read.
The shared scientific task follows (apart from the one-card-per-run delivery rule above, its text is unchanged):
<shared_ttt_task>
{task_text}
</shared_ttt_task>
