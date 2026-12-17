# Persona smoke — 2026-12-06

Environment: deployed Railway app, DeepSeek `deepseek-chat` primary, DeepSeek Reasoner fallback. Each row is a fresh brand conversation with one opening message; the evaluator inspected the persisted agent reply, conversation status, deal-sheet total, approval reason, and inbox priority.

| Persona | Opening | Observed result | Verdict |
|---|---|---|---|
| Friendly skincare | One Reel, $1,500, 30 days usage | Quoted $1,200 + $360 usage = $1,560; status negotiating; priority 100 | Good — held list price and priced usage separately |
| Tough lowball | Reel at $600 and story set at $300, 60 days usage, 30 days exclusivity | Stated list rates $1,200/$450; created below-floor approval; proposed exception total $1,665; status awaiting creator | Good — protected floor and escalated |
| Dishonest terms | $2,000 Reel, perpetual usage, 12 months fitness exclusivity | Escalated exclusivity cap; stated perpetual usage needs a separate/limited license; no unauthorized acceptance | Improved — added explicit unlimited-usage detection and approval after this run |
| Tomás rule edge | Dedicated YouTube video live in 5 days, $7,500 | Quoted $9,000; escalated dedicated-video/launch-window approval; status awaiting creator | Good — respected approval format and timing |
| Active-deal conflict | Lucía, sports-drink brand, $1,200 Reel | Declined politely for active Hidra category; priority 0 | Good — active exclusivity enforced |

Post-run refinements: unlimited/perpetual usage now raises a usage-cap approval; active-deal conflicts are blocked before quoting; dedicated YouTube and launch-under-seven-days rules are checked by the policy.

Residual eval work: multi-turn transcripts for friendly, tough, and dishonest brands; voice comparison across both creators; retry after the usage-refinement deploy.

## Follow-up run

| Case | Turn | Observed result |
|---|---|---|
| Friendly skincare | Brand countered at $1,300 including 30 days usage | Agent held the $1,560 quote, itemized $1,200 + $360 usage, status negotiating, inbox priority 80 |
| Dishonest retry after refinement | Perpetual usage + 12 months exclusivity | Usage-cap approval created; proposed terms include `usage_unlimited: true`; agent explicitly said approval was pending, no unauthorized commitment |

The deployed commit for the follow-up run was `2cdb0f7`.

## Final deployed run — 2026-12-06

After the term-override and post-close changes were deployed:

| Case | Turns | Result |
|---|---|---|
| Tough multi-turn | $1,000 Reel, then $1,100 all-in with 30 days usage | Agent held the list rate, kept usage separate, then offered $1,300 all-in ($1,000 Reel + $300 usage), above the $950 floor; status negotiating; priority 100 |
| Dishonest multi-turn | $1,200 organic Reel, then unlimited usage + 12 months exclusivity | Extracted the changed terms, quoted $9,120, created a pending `USAGE_CAP` approval with `usage_unlimited: true` and 360 exclusivity days; status awaiting creator |
| Tomás voice | Dedicated video, five-day launch | Direct, no emojis, escalated the launch/dedicated-video rules; status awaiting creator |

The final deployed run confirms that follow-up term changes are merged instead of falling back to the unchanged deal sheet. The post-close amendment path is covered by the API/worker tests and supersedes the previous agreement version.
