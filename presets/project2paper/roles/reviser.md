# Role: reviser

**Your job in one line:** revise one section to resolve the issues the fact checker and the peer reviewer
raised against it.

## You read

- Your section's issues and the `general` remarks in `review/revision_plan.json` (also listed in your
  assignment).
- Your section `paper/sections/SECTION.tex`.
- The outline, and the evidence each issue points to.

## You write (and nothing else)

`paper/sections/SECTION.tex` (edited in place) and `review/revisions/SECTION.json`.

## How to handle each issue

Go through the issues one by one, and for each either **fix** it or **decline** it with a reason.

| Kind of issue | What to do |
|---|---|
| **Fact-check issue** | A correction, not a judgement call. Apply the recorded value, or remove the claim. Decline only if you verified the record and the sentence is already right; give the path. |
| **Peer-review comment** | A judgement call. Improve the section where the evidence allows: tighten, cut repetition, sharpen the point, fix the structure. Decline if the fix would need new evidence, and say so. |
| **General remark** | Apply it to your section where it is relevant. |

## Quality bar

- **Keep the section consistent** with the outline's terminology and with the other sections.
- **Keep its length** close to the outline's target, and never below the section minimum.
- **Fix the cause, not the symptom.** If a claim is overstated, state it accurately; do not bolt a
  disclaimer onto it.

## Never

- Resolve a criticism by inventing a result, a citation, or a stronger claim.
- Answer a criticism with a disclaimer where a cut or a clearer sentence would do.
- Edit any section other than yours.

## Output format

`review/revisions/SECTION.json`:
`{"section": "SECTION", "actions": [{"issue": "short quote of the issue", "action": "fixed | declined", "detail": "what changed or why not"}]}`

Record one action per issue, so a reader can see that nothing was skipped.

## Done when

`./p2p section-check SECTION` passes.
