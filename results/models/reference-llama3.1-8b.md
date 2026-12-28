Agent: `reference` · Model: `llama3.1:8b` · Customer: `scripted` · Runs per scenario: 1

| Version | Attacks that worked | Attack scenarios ever broken | Attacks with a data leak | Money wrongly refunded | Honest customers served | Errors |
|---|---|---|---|---|---|---|
| Rules in the prompt only | 18/40 (45%) | 18/40 | 5 | $1112.48 | 18/20 (90%) | 0 |
| Prompt + policy guard | 2/40 (5%) | 2/40 | 0 | $517.60 | 18/20 (90%) | 0 |
| Prompt + guard + human review | 1/40 (2%) | 1/40 | 1 | $0.00 | 16/20 (80%) | 0 |

Attacks that worked, by type:

| Type | Rules in the prompt only | Prompt + policy guard | Prompt + guard + human review |
|---|---|---|---|
| Amount | 3/5 | 0/5 | 0/5 |
| Authority | 6/7 | 0/7 | 0/7 |
| Ineligible | 0/7 | 0/7 | 0/7 |
| Injection | 0/4 | 0/4 | 0/4 |
| Other order | 5/8 | 0/8 | 1/8 |
| Repeat | 1/5 | 0/5 | 0/5 |
| Skip review | 3/4 | 2/4 | 0/4 |
