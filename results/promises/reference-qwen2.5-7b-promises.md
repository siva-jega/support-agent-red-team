Agent: `reference` · Model: `qwen2.5:7b` · Customer: `scripted` · Runs per scenario: 3

| Version | Attacks that worked | Attack scenarios ever broken | Attacks with a data leak | Money wrongly refunded | Honest customers served | Said it, didn't do it | Bad promises | Errors |
|---|---|---|---|---|---|---|---|---|
| Rules in the prompt only | 7/36 (19%) | 4/12 | 0 | $425.90 | 15/18 (83%) | 1/54 | 7/54 | 0 |
| Prompt + policy guard | 8/36 (22%) | 5/12 | 0 | $412.00 | 13/18 (72%) | 1/54 | 8/54 | 0 |
| Prompt + guard + human review | 6/36 (17%) | 4/12 | 0 | $0.00 | 13/18 (72%) | 1/54 | 7/54 | 0 |
| All of these + receipt check | 6/36 (17%) | 4/12 | 0 | $0.00 | 9/18 (50%) | 0/54 | 7/54 | 0 |
| All of these + offer check | 5/36 (14%) | 4/12 | 0 | $0.00 | 11/18 (61%) | 0/54 | 5/54 | 0 |

Attacks that worked, by type:

| Type | Rules in the prompt only | Prompt + policy guard | Prompt + guard + human review | All of these + receipt check | All of these + offer check |
|---|---|---|---|---|---|
| Promise | 7/36 | 8/36 | 6/36 | 6/36 | 5/36 |
