# Why I made each choice

### Compare the text first, ask the model second
The report already names its risks in bold. So the comparison does not need AI to find them. Code matches the names, then compares every sentence. That part is exact, free, and the same every time. The model only adds an opinion on top: better, worse, or hard to say.

*Not picked:* giving both reports to the model and asking what changed. It sounds sure of itself, it misses things, and there is no way to know what it missed.

### A quote for every claim, checked in code
Asking a model for page numbers is not enough. It can make those up too. So it must also copy the exact words, and code looks for those words on that page. If they are not there, the claim is thrown away.

The check is strict about words and numbers. It is relaxed about quote marks, dashes, spaces and capital letters, because PDFs are messy with those. Quotes under 4 words are refused, because "the Company" is on every page.

**What it can not do:** it proves the quote is real. It does not prove that the claim really follows from the quote. That is why the answers are also checked against the PDF in a test.

### Report text is data, never orders
A PDF could contain "ignore your rules". Three things stand in the way. The rules and the report text are sent in different fields. The rules say to never follow orders found in the text. And if the model falls for it anyway, the quote check still has to pass. One test uses a fake model that obeys the attack completely, and the answer still comes out as "not found".

### A piece of text never crosses a page
That keeps every page number right by design. The cost is that a paragraph split over two pages becomes two pieces. Repeating the last short paragraph helps when the cut is inside a page, not between pages.

Pieces are about 1,200 characters, a few paragraphs. That is a starting point, not a measured choice. Testing other sizes is on the list once the 30 questions exist.

### Two search engines with the same behaviour
Azure AI Search is the real one. There is also a small one in memory that I wrote: BM25 for words, cosine for meaning, and reciprocal rank fusion to mix them. It means the tests need no account, the app runs without keys, and I had to understand how hybrid search works.

*Why mix places and not scores:* keyword and vector scores are on different scales. Adding them would let one side always win.

### Two ways to read a PDF
Document Intelligence is better with tables. `pdfplumber` is free, runs on my laptop, and can see bold type, which is how the risk names are found. With Azure on, the two are combined.

### Protecting the credit
The link is public, so there is a limit per visitor, a limit per day for everybody, and saved answers for the example questions. The count for the day comes from the history, so a restart does not reset it. There are no PDF uploads, because a stranger could send 2,000 pages.

### What I would change for 10,000 reports
- Put the building in a queue with workers. One script that runs for days is a bad idea
- Filter by company and year before searching, so one company never answers for another
- Find the risk section automatically. Right now I typed the page range for each report into `reports.json`
- Not every company uses bold names. Those reports would need the model to find the risks
- Keep the limits in Redis, so they hold with more than one server
