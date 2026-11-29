VERSION='interesting-read-all-then-score-v2'

PROTOCOL='''Each judge independently completes one round: first read through all ideas in this batch and take notes, before starting any scoring. The batch may contain only 1 or 5 cards; it is not required to fill up to 10 or 15 cards.
When there is a lot of material, pre-reading is split into batches of at most 5 cards; all pre-reading batches must be completed before entering scoring. Pre-reading records only mechanism, strengths, limitations and evidence; it gives no numeric scores and no rankings.
After all pre-reading is finished, formal scoring proceeds in the frozen order in batches of at most 5 cards, covering every card in this batch. The complete original texts, pre-reading notes and scale notes from before are passed explicitly. The first scoring of each card must be complete and deliverable.
Your own memory is passed independently; do not look at other judges' or other repetitions' scores. Other cards only help understanding and calibration; they cannot supply missing evidence for the current card, and no distribution, quota or ranking is imposed.
The scoring loop may leave scores unchanged, and may revise at most one previously scored card; it must not revise a card scored for the first time in the current batch. A revision must state the specific bias of the old judgment, the triggering card in the current batch, and evidence from the revised card's own original text; do not change scores to produce a distribution.
Return only strict JSON whose top level is exactly notes, calibration_note, assessments, revisions.
notes is exactly one object per card in the current batch, with fields card_id, mechanism, strength, limitation, evidence_quote (a verbatim quote of at least 8 characters from this card's body text, without line numbers).
calibration_note is a non-empty string recording your own understanding of the Interesting scale; it does not prescribe a distribution. The pre-reading notes and calibration_note must not contain numeric scores or rankings.
assessments is an empty array during pre-reading; during scoring it is exactly one per card in the current batch.
Each assessment contains exactly card_id, score (integer 0–100 or null), reason (specific grounds), departure (the turn relative to the conventional template), evidence_quote (a verbatim quote of at least 8 characters from this card's body text), uncertainty (unverified conditions), revision_from_notes (correction relative to the pre-reading notes, or none).
revisions is empty during pre-reading; during scoring it is 0 or 1 objects with fields card_id, reason, trigger_card_ids (array of non-empty card IDs from the current batch), assessment (the complete new assessment of the revised earlier card). The score must actually change.
'''

def stages(ids):
    if not ids or len(ids)!=len(set(ids)):raise ValueError('Need nonempty unique cards')
    chunks=[ids[i:i+5] for i in range(0,len(ids),5)]
    return [{'stage_id':f'{i:02d}-{kind}','kind':kind,'card_ids':chunk}
            for i,(kind,chunk) in enumerate([(kind,c) for kind in ('read','score') for c in chunks],1)]
