# Single with web access (Astra S11 web-draft batch, 2026-11-27)

This is the source snapshot actually used by the **web group** (webdraft) of the 2026-11-27 two-group Astra S11 comparison. The control group (offline group) used the same runtime, the same model and the same InsightPro library, only without public egress; both groups ran 5 independent runs per domain, each run delivering 1 idea card (Top1), for 38 × 5 = 190 slots in total.

| Item | Web group | Offline group |
|---|---|---|
| Generation model | `gpt-6-astra` / xhigh | same |
| Codex window / compaction threshold / per-turn budget | 1,050,000 / 900,000 / 43,200 s | same |
| InsightPro | the same frozen library, accessed through a host Unix socket | same |
| Public web | the sandbox is still `--unshare-net`; the only egress is a host-side HTTPS proxy, one per run (`host/web_proxy.py`), and every connection is logged to `gate/egress.log` | none; `web_search.py` points to the frozen local corpus |
| Prompt | `prompts/generation_api_top1.md` (the web prior-art search is a required step) | the corresponding offline version; differences in `provenance/prompt_offline_to_web.diff` |
| Search tool | `tools/web_search.py`: arXiv / OpenAlex / Crossref / DataCite search, `citing` for later citing work, bounded reading of original sources | differences in `provenance/web_search_offline_to_web.diff` |

Egress proxy rules: only ports 443/80 are allowed; model relays and private/loopback addresses are refused (the agent cannot reach the model API directly); rate limits are applied per host across all runs (arXiv API connections at least 3.5 s apart); OpenAlex is forwarded on the host side with the project key attached, and the key never enters the sandbox. Native output validation is unchanged.

## Contents

- `prompts/generation_api_top1.md`: the web-group prompt, translated into English for this release; the runs used the Chinese original, whose hash is recorded in `SOURCE.json`.
- `tools/web_search.py`: the public search tool inside the sandbox; the only change is the 2026-11-27 rename of the `IDEAX_*` environment variables and the User-Agent to InsightPro, everything else is as it was.
- `host/run_astra.py`, `host/runner/`: the host-side single-slot launcher and the native worker binding; `host/web_proxy.py`: the egress proxy; `host/arxiv_slot.py`: the arXiv spacing shared across processes. The few Chinese quotations in their comments are translated into English for this release; the code is unchanged.
- `provenance/`: line-by-line differences from the offline group's prompt and search tool. The prompt diff compares the English translations of the two prompts, which share their common passages word for word.
- `SOURCE.json`: each file's source path and SHA-256 (`verbatim` = byte-identical, `renamed` = only the project name changed).

This is a deployment source snapshot, not a ready-to-run entry point: machine paths, model gateway ports and credential file locations are kept as they were and must be reconfigured for your own environment. It is not one of the four portable configurations of `system/run.py`, and `scripts/check_release.py` only checks file hashes.
