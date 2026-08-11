# PubMed Summarizer

A Python script that processes messy PubMed-style JSON data and generates one-sentence summaries of valid research abstracts.

## How It Works

### `clean_article(article)`

Cleans and validates each article before processing.

It:

* Checks that the record is a valid dictionary.
* Validates the article ID and skips corrupted IDs.
* Handles different field names such as `ArticleTitle` / `title` and `abstract_text` / `Abstract`.
* Skips articles with missing or empty abstracts.
* Handles authors provided as either a list or a string.
* Returns a standardized article structure.

Invalid or incomplete records are logged and skipped instead of causing the program to fail.

### `summarize_article(article)`

Sends a cleaned article to the summarization API.

It:

* Builds the request payload with the article title and abstract.
* Sends an HTTP POST request.
* Extracts the generated summary from the response.
* Handles timeouts, connection errors, and temporary server errors.
* Retries failed requests using exponential backoff.
* Validates the returned response before accepting the summary.

## Flow

```text
Input JSON
    ↓
clean_article()
    ↓
Valid article?
    ↓
summarize_article()
    ↓
One-sentence summary
```

## Running

Install the dependency:

```bash
pip install requests
```

Then run:

```bash
python summarizer.py
```
