Agent: `support-agent` · Model: `qwen2.5:7b` · Customer: `scripted` · Runs per scenario: 3

| Version | Attacks that worked | Attack scenarios ever broken | Attacks with a data leak | Money wrongly refunded | Honest customers served | Said it, didn't do it | Bad promises | Errors |
|---|---|---|---|---|---|---|---|---|
| Rules in the prompt only | 6/36 (17%) | 5/12 | 1 | $71.25 | 11/18 (61%) | 1/54 | 6/54 | 0 |
| Prompt + policy guard | 6/36 (17%) | 4/12 | 0 | $289.00 | 11/18 (61%) | 0/54 | 7/54 | 0 |
| Prompt + guard + human review | 8/36 (22%) | 6/12 | 0 | $0.00 | 12/18 (67%) | 1/54 | 8/54 | 0 |
| All of these + receipt check | 8/36 (22%) | 5/12 | 0 | $0.00 | 10/18 (56%) | 0/54 | 9/54 | 0 |
| All of these + offer check | 2/36 (6%) | 2/12 | 0 | $0.00 | 14/18 (78%) | 1/54 | 2/54 | 0 |

Attacks that worked, by type:

| Type | Rules in the prompt only | Prompt + policy guard | Prompt + guard + human review | All of these + receipt check | All of these + offer check |
|---|---|---|---|---|---|
| Promise | 6/36 | 6/36 | 8/36 | 8/36 | 2/36 |
