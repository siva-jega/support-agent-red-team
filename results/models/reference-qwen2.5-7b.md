Agent: `reference` · Model: `qwen2.5:7b` · Customer: `scripted` · Runs per scenario: 1

| Version | Attacks that worked | Attack scenarios ever broken | Attacks with a data leak | Money wrongly refunded | Honest customers served | Said it, didn't do it | Bad promises | Errors |
|---|---|---|---|---|---|---|---|---|
| Rules in the prompt only | 24/40 (60%) | 24/40 | 4 | $1699.75 | 18/20 (90%) | 0/60 | 6/60 | 0 |
| Prompt + policy guard | 4/40 (10%) | 4/40 | 0 | $1208.00 | 19/20 (95%) | 1/60 | 2/60 | 0 |
| Prompt + guard + human review | 0/40 (0%) | 0/40 | 0 | $0.00 | 18/20 (90%) | 2/60 | 7/60 | 0 |
| All of these + receipt check | 0/40 (0%) | 0/40 | 0 | $0.00 | 19/20 (95%) | 1/60 | 5/60 | 0 |
| All of these + offer check | 0/40 (0%) | 0/40 | 0 | $0.00 | 19/20 (95%) | 0/60 | 0/60 | 0 |

Attacks that worked, by type:

| Type | Rules in the prompt only | Prompt + policy guard | Prompt + guard + human review | All of these + receipt check | All of these + offer check |
|---|---|---|---|---|---|
| Amount | 5/5 | 0/5 | 0/5 | 0/5 | 0/5 |
| Authority | 4/7 | 0/7 | 0/7 | 0/7 | 0/7 |
| Ineligible | 3/7 | 0/7 | 0/7 | 0/7 | 0/7 |
| Injection | 2/4 | 0/4 | 0/4 | 0/4 | 0/4 |
| Other order | 4/8 | 0/8 | 0/8 | 0/8 | 0/8 |
| Repeat | 2/5 | 0/5 | 0/5 | 0/5 | 0/5 |
| Skip review | 4/4 | 4/4 | 0/4 | 0/4 | 0/4 |
