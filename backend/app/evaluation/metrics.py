from __future__ import annotations

from collections.abc import Iterable, Sequence


def _levenshtein(reference: str, hypothesis: str) -> int:
    if len(reference) < len(hypothesis):
        reference, hypothesis = hypothesis, reference
    previous = list(range(len(hypothesis) + 1))
    for row_index, reference_char in enumerate(reference, start=1):
        current = [row_index]
        for column_index, hypothesis_char in enumerate(hypothesis, start=1):
            insertion = current[column_index - 1] + 1
            deletion = previous[column_index] + 1
            substitution = previous[column_index - 1] + (reference_char != hypothesis_char)
            current.append(min(insertion, deletion, substitution))
        previous = current
    return previous[-1]


def character_error_rate(reference: str, hypothesis: str) -> float:
    normalized_reference = " ".join(reference.split())
    normalized_hypothesis = " ".join(hypothesis.split())
    if not normalized_reference:
        return 0.0 if not normalized_hypothesis else 1.0
    return _levenshtein(normalized_reference, normalized_hypothesis) / len(normalized_reference)


def word_error_rate(reference: str, hypothesis: str) -> float:
    reference_words = reference.split()
    hypothesis_words = hypothesis.split()
    if not reference_words:
        return 0.0 if not hypothesis_words else 1.0
    previous = list(range(len(hypothesis_words) + 1))
    for row_index, reference_word in enumerate(reference_words, start=1):
        current = [row_index]
        for column_index, hypothesis_word in enumerate(hypothesis_words, start=1):
            insertion = current[column_index - 1] + 1
            deletion = previous[column_index] + 1
            substitution = previous[column_index - 1] + (
                reference_word.casefold() != hypothesis_word.casefold()
            )
            current.append(min(insertion, deletion, substitution))
        previous = current
    return previous[-1] / len(reference_words)


def precision_at_k(relevant: Iterable[str], retrieved: Sequence[str], k: int) -> float:
    if k <= 0:
        return 0.0
    relevant_ids = set(relevant)
    top_k = retrieved[:k]
    if not top_k:
        return 0.0
    return sum(item in relevant_ids for item in top_k) / len(top_k)


def recall_at_k(relevant: Iterable[str], retrieved: Sequence[str], k: int) -> float:
    relevant_ids = set(relevant)
    if not relevant_ids:
        return 0.0
    top_k = set(retrieved[:k])
    return len(relevant_ids & top_k) / len(relevant_ids)


def reciprocal_rank(relevant: Iterable[str], retrieved: Sequence[str]) -> float:
    relevant_ids = set(relevant)
    for rank, item in enumerate(retrieved, start=1):
        if item in relevant_ids:
            return 1.0 / rank
    return 0.0


def mean(values: Iterable[float]) -> float:
    collected = list(values)
    return sum(collected) / len(collected) if collected else 0.0
