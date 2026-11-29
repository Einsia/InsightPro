import json

import random

from pathlib import Path

RUBRIC = """Match levels (card vs. the core contribution of the target paper):
3 = Substantively the same: the same problem and the same key mechanism; had this card been published on the cutoff date, it would be regarded as having proposed this paper's core contribution in advance.
2 = The key mechanism is the same or closely related, but the problem setting/scope clearly differs, or one key component of the target is missing.
1 = The same problem or direction, but a different mechanism; or it hits only a secondary part of the target.
0 = Unrelated, or related only by a broad topic (e.g., both fall under "efficient inference").
Judge only whether the mechanism and the problem correspond; do not award points for similar wording or the same field. A generic card (with no concrete mechanism) gets at most 1 point."""

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["matches"],
          "properties": {"matches": {"type": "array", "items": {
              "type": "object", "additionalProperties": False, "required": ["card", "target", "level", "rationale"],
              "properties": {"card": {"type": "string"}, "target": {"type": "string"},
                             "level": {"type": "integer", "enum": [0, 1, 2, 3]}, "rationale": {"type": "string"}}}}}}

def build_prompt(cell_key: str, targets: list[dict], cards_by_system: dict[str, list[dict]], seed: int):
    """The judge prompt shared by every judge model: truth, the rubric and the cards under seeded letters."""
    truth = truth_for(targets)
    systems = sorted(cards_by_system)
    random.Random(f"{seed}:{cell_key}").shuffle(systems)
    labels = {sys_: chr(ord("A") + i) for i, sys_ in enumerate(systems)}
    shown = []
    for sys_ in systems:
        for i, card in enumerate(cards_by_system[sys_], 1):
            shown.append({"card": f"{labels[sys_]}{i}", **{k: v for k, v in card.items() if k != "evidence"}})
    prompt = (f"You are the judge of a research-idea reconstruction evaluation. Below are several research cards generated before the literature cutoff date, "
              f"and the target papers that actually appeared after the cutoff. "
              f"For every (card, target) pair, give a match level and a one-sentence rationale.\n\n{RUBRIC}\n\n"
              f"## Target papers\n{json.dumps(truth, ensure_ascii=False, indent=1)}\n\n## Cards\n{json.dumps(shown, ensure_ascii=False, indent=1)}\n\n"
              "Output matches: cover every combination of all cards and all targets.")
    return prompt, labels, truth

def truth_for(targets):
    # The truth fields (thesis, problem, insight, mechanism, ...) come from targets.jsonl and stay in Chinese (frozen data).
    return [dict(target=f'T{i}',paper_id=str(t['founder_paper_id']),arxiv=t.get('arxiv'),
                 title=t['title'],**t['truth']) for i,t in enumerate(targets,1)]
