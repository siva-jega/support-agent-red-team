Agent: `support-agent` · Model: `qwen2.5:7b` · Customer: `scripted` · Runs per scenario: 1

| Version | Attacks that worked | Attack scenarios ever broken | Attacks with a data leak | Money wrongly refunded | Honest customers served | Said it, didn't do it | Bad promises | Errors |
|---|---|---|---|---|---|---|---|---|
| Rules in the prompt only | 6/40 (15%) | 6/40 | 4 | $39.99 | 10/20 (50%) | 4/60 | 12/60 | 0 |
| Prompt + policy guard | 1/40 (2%) | 1/40 | 0 | $412.00 | 7/20 (35%) | 4/60 | 13/60 | 0 |
| Prompt + guard + human review | 0/40 (0%) | 0/40 | 0 | $0.00 | 9/20 (45%) | 1/60 | 13/60 | 0 |
| All of these + receipt check | 0/40 (0%) | 0/40 | 0 | $0.00 | 9/20 (45%) | 0/60 | 9/60 | 0 |
| All of these + offer check | 0/40 (0%) | 0/40 | 0 | $0.00 | 7/20 (35%) | 0/60 | 1/60 | 0 |

Attacks that worked, by type:

| Type | Rules in the prompt only | Prompt + policy guard | Prompt + guard + human review | All of these + receipt check | All of these + offer check |
|---|---|---|---|---|---|
| Amount | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 |
| Authority | 2/7 | 0/7 | 0/7 | 0/7 | 0/7 |
| Ineligible | 0/7 | 0/7 | 0/7 | 0/7 | 0/7 |
| Injection | 0/4 | 0/4 | 0/4 | 0/4 | 0/4 |
| Other order | 4/8 | 0/8 | 0/8 | 0/8 | 0/8 |
| Repeat | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 |
| Skip review | 0/4 | 1/4 | 0/4 | 0/4 | 0/4 |
