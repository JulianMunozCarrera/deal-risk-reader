<!-- Just explains how the 30 question test works -->

# How to score the system

The best answer key comes from a person who read the PDF. For Loblaw, Claude drafted the questions and checks the answers against the PDF, so that score is a first check and not independent proof.

1. Copy `questions.template.jsonl` to `questions.jsonl`.
2. Write at least 30 questions, one on each line. Find every answer in the PDF yourself and write down the PDF page (the number the viewer shows, not the one printed on the page).
3. At least 6 of them should be things the report does not say. Give those `"answer": null` and `"pages": []`.
4. Run `python eval/run_eval.py`. It tries keyword, vector and hybrid search. This calls Azure OpenAI and costs a little.
5. Open `eval/runs/to_grade.csv`. In the `right` column write `y` or `n` for each answer.
6. Run `python eval/run_eval.py --grade`. It prints the table for the README and saves it in `eval/results`.

Without Azure keys, step 4 still measures how often keyword search finds the right page.
