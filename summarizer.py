import json
import time
import logging
from pathlib import Path

import requests


# -----------------------------
# Configuration
# -----------------------------

API_URL = "http://192.168.1.100:8000/v1/chat/completions"
MODEL_NAME = "Llama-3.3-70B-Instruct"

INPUT_FILE = "input.json"
OUTPUT_FILE = "results.json"

REQUEST_TIMEOUT = 60
MAX_RETRIES = 3

SYSTEM_PROMPT = (
    "You are a medical research assistant. "
    "Summarize clinical study outcomes accurately and concisely."
)

USER_PROMPT = (
    "Summarize the clinical outcome of this study in one sentence.\n\n"
    "Abstract:\n"
)


# -----------------------------
# Logging
# -----------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

logger = logging.getLogger(__name__)


# -----------------------------
# Load JSON
# -----------------------------

def load_json(filename):
    try:
        with open(filename, "r", encoding="utf-8") as file:
            data = json.load(file)

        if not isinstance(data, list):
            raise ValueError("Input JSON must contain a list of articles.")

        return data

    except FileNotFoundError:
        logger.error("Input file not found: %s", filename)
        raise

    except json.JSONDecodeError as e:
        logger.error("Invalid JSON: %s", e)
        raise



def clean_article(article):


    if not isinstance(article, dict):
        logger.warning("Skipping corrupted article: not a JSON object")
        return None

    # ID can be string, integer, etc.
    article_id = article.get("id")

    if article_id is None:
        logger.warning("Skipping article with missing ID")
        return None

    article_id = str(article_id).strip()

    if not article_id or article_id == "ERR_NOT_FOUND":
        logger.warning("Skipping corrupted article: %s", article_id)
        return None

    # Legacy database uses different names for title
    title = article.get("ArticleTitle")

    if title is None:
        title = article.get("title")

    if title is None:
        title = ""

    title = str(title).strip()

    # Legacy database uses different names for abstract
    abstract = article.get("abstract_text")

    if abstract is None:
        abstract = article.get("Abstract")

    # An abstract is required for summarization
    if abstract is None:
        logger.warning(
            "Skipping article %s: missing abstract",
            article_id
        )
        return None

    abstract = str(abstract).strip()

    if not abstract:
        logger.warning(
            "Skipping article %s: empty abstract",
            article_id
        )
        return None

    # Authors can be a list or a string
    authors = article.get("authorList")

    if authors is None:
        authors = article.get("authors")

    if authors is None:
        authors = []

    if isinstance(authors, str):
        authors = [authors]

    elif isinstance(authors, list):
        authors = [
            str(author).strip()
            for author in authors
            if author is not None
        ]

    else:
        authors = []

    return {
        "id": article_id,
        "title": title,
        "abstract": abstract,
        "authors": authors
    }


# -----------------------------
# Create LLM payload
# -----------------------------

def create_payload(article):
    prompt = USER_PROMPT + article["abstract"]

    return {
        "model": MODEL_NAME,
        "messages": [
            {
                "role": "system",
                "content": SYSTEM_PROMPT
            },
            {
                "role": "user",
                "content": prompt
            }
        ],
        "temperature": 0.2,
        "max_tokens": 100
    }


# -----------------------------
# Call Llama / vLLM
# -----------------------------

def summarize_article(article):
    payload = create_payload(article)

    for attempt in range(1, MAX_RETRIES + 1):

        try:
            logger.info(
                "Sending article %s (attempt %d/%d)",
                article["id"],
                attempt,
                MAX_RETRIES
            )

            response = requests.post(
                API_URL,
                json=payload,
                timeout=REQUEST_TIMEOUT
            )

            # Retry server-side temporary errors
            if response.status_code >= 500:
                raise requests.exceptions.HTTPError(
                    f"Server returned {response.status_code}"
                )

            # Don't retry bad requests
            response.raise_for_status()

            data = response.json()

            summary = data["choices"][0]["message"]["content"]

            if not isinstance(summary, str) or not summary.strip():
                raise ValueError("LLM returned an empty summary")

            return summary.strip()

        except (
            requests.exceptions.Timeout,
            requests.exceptions.ConnectionError,
            requests.exceptions.HTTPError
        ) as e:

            logger.warning(
                "Request failed for %s: %s",
                article["id"],
                e
            )

            if attempt < MAX_RETRIES:
                # Exponential backoff:
                # 2 sec → 4 sec → 8 sec
                delay = 2 ** attempt

                logger.info(
                    "Retrying in %d seconds...",
                    delay
                )

                time.sleep(delay)

            else:
                logger.error(
                    "Giving up on article %s",
                    article["id"]
                )

        except (KeyError, IndexError, ValueError) as e:

            # These usually indicate a malformed response,
            # not a temporary network problem.
            logger.error(
                "Invalid response for article %s: %s",
                article["id"],
                e
            )

            break

        except Exception as e:

            logger.exception(
                "Unexpected error processing %s: %s",
                article["id"],
                e
            )

            break

    return None


# -----------------------------
# Main processing pipeline
# -----------------------------

def main():

    logger.info("Loading input data...")

    raw_articles = load_json(INPUT_FILE)

    logger.info(
        "Loaded %d raw records",
        len(raw_articles)
    )

    results = []

    for raw_article in raw_articles:

        article = clean_article(raw_article)

        if article is None:
            continue

        summary = summarize_article(article)

        if summary is None:
            # Keep processing other articles
            continue

        result = {
            "id": article["id"],
            "title": article["title"],
            "summary": summary
        }

        results.append(result)

        # Save after every successful request.
        # If the program crashes halfway through,
        # already completed results aren't lost.
        save_results(results)

    logger.info(
        "Finished. Successfully summarized %d articles.",
        len(results)
    )


# -----------------------------
# Save results
# -----------------------------

def save_results(results):

    output_path = Path(OUTPUT_FILE)

    with open(output_path, "w", encoding="utf-8") as file:
        json.dump(
            results,
            file,
            indent=2,
            ensure_ascii=False
        )


# -----------------------------
# Entry point
# -----------------------------

if __name__ == "__main__":
    main()