# How to score the system

The test questions have to be written by a person who read the PDF. If an AI writes the questions and the answers, the test only shows that the AI agrees with itself.

1. Copy `questions.template.jsonl` to `questions.jsonl`.
2. Write at least 30 questions, one on each line. Find every answer in the PDF yourself and write down the PDF page (the number the viewer shows, not the one printed on the page).
3. At least 6 of them should be things the report does not say. Give those `"answer": null` and `"pages": []`.
4. Run `python eval/run_eval.py`. It tries keyword, vector and hybrid search. This calls Azure OpenAI and costs a little.
5. Open `eval/runs/to_grade.csv`. In the `right` column write `y` or `n` for each answer.
6. Run `python eval/run_eval.py --grade`. It prints the table for the README and saves it in `eval/results`.

Without Azure keys, step 4 still measures how often keyword search finds the right page.
