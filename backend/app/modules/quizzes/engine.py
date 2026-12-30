"""Deterministic question selection and grading for versioned APPSC assessments."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Any


def question_count_for_topics(completed_topic_count: int, bands: list[dict[str, Any]]) -> int:
    if completed_topic_count < 1:
        return 0
    for band in bands:
        minimum = int(band["minimum_topics"])
        maximum = band.get("maximum_topics")
        if completed_topic_count >= minimum and (
            maximum is None or completed_topic_count <= int(maximum)
        ):
            return int(band["question_count"])
    raise ValueError("Cumulative question bands do not cover the completed topic count")


def _difficulty_targets(count: int, distribution: dict[str, int]) -> dict[str, int]:
    exact = {
        key: Decimal(count * percentage) / Decimal(100) for key, percentage in distribution.items()
    }
    targets = {key: int(value) for key, value in exact.items()}
    remaining = count - sum(targets.values())
    for key in sorted(exact, key=lambda item: exact[item] - targets[item], reverse=True)[
        :remaining
    ]:
        targets[key] += 1
    return targets


def select_balanced_questions(
    candidates: list[Any],
    *,
    question_count: int,
    difficulty_distribution: dict[str, int],
    recently_used_ids: set[str],
) -> list[tuple[Any, bool]]:
    """Spread first across requested difficulty and then round-robin across syllabus topics."""
    targets = _difficulty_targets(question_count, difficulty_distribution)
    selected: list[tuple[Any, bool]] = []
    selected_version_ids: set[str] = set()

    for difficulty, target in targets.items():
        pool = [item for item in candidates if item.difficulty == difficulty]
        fresh = [item for item in pool if str(item.stable_id) not in recently_used_ids]
        ordered = _round_robin_by_topic(fresh)
        selected.extend((item, False) for item in ordered[:target])
        selected_version_ids.update(str(item.id) for item in ordered[:target])

    missing = question_count - len(selected)
    if missing:
        fresh_unselected = [
            item
            for item in candidates
            if str(item.id) not in selected_version_ids
            and str(item.stable_id) not in recently_used_ids
        ]
        fresh_fallback = _round_robin_by_topic(fresh_unselected)[:missing]
        selected.extend((item, False) for item in fresh_fallback)
        selected_version_ids.update(str(item.id) for item in fresh_fallback)

    missing = question_count - len(selected)
    if missing:
        remaining = [
            item
            for item in candidates
            if str(item.id) not in selected_version_ids and str(item.stable_id) in recently_used_ids
        ]
        selected.extend((item, True) for item in _round_robin_by_topic(remaining)[:missing])
    return selected[:question_count]


def _round_robin_by_topic(items: list[Any]) -> list[Any]:
    grouped: dict[str, list[Any]] = defaultdict(list)
    for item in items:
        grouped[str(item.topic_node_id)].append(item)
    for group in grouped.values():
        group.sort(key=lambda item: (str(item.stable_id), int(item.version_number)))
    output: list[Any] = []
    while any(grouped.values()):
        for topic_id in sorted(grouped):
            if grouped[topic_id]:
                output.append(grouped[topic_id].pop(0))
    return output


def grade_responses(
    items: list[dict[str, Any]],
    marking_rules: dict[str, Any],
) -> dict[str, Any]:
    marks_per_question = Decimal(str(marking_rules["marks_per_question"]))
    numerator = Decimal(int(marking_rules["negative_marking_numerator"]))
    denominator = Decimal(int(marking_rules["negative_marking_denominator"]))
    penalty_per_wrong = marks_per_question * numerator / denominator
    score = Decimal(0)
    negative_marks = Decimal(0)
    correct = 0
    incorrect = 0
    unanswered = 0
    topic_stats: dict[str, dict[str, Any]] = {}
    difficulty_stats: dict[str, dict[str, Any]] = {}
    review: list[dict[str, Any]] = []

    for item in items:
        snapshot = item["question_snapshot"]
        response = item["selected_option_id"]
        correct_option = snapshot["answer_key"]["correct_option_id"]
        is_correct = response is not None and response == correct_option
        if response is None:
            unanswered += 1
            awarded = Decimal(0)
        elif is_correct:
            correct += 1
            awarded = marks_per_question
            score += awarded
        else:
            incorrect += 1
            awarded = -penalty_per_wrong
            negative_marks += penalty_per_wrong
            score += awarded

        topic_id = snapshot["topic"]["id"]
        topic_title = snapshot["topic"]["title"]
        topic = topic_stats.setdefault(
            topic_id,
            {"topic_id": topic_id, "topic_title": topic_title, "total": 0, "correct": 0},
        )
        topic["total"] += 1
        topic["correct"] += int(bool(is_correct))
        difficulty = snapshot["difficulty"]
        difficulty_row = difficulty_stats.setdefault(
            difficulty, {"difficulty": difficulty, "total": 0, "correct": 0}
        )
        difficulty_row["total"] += 1
        difficulty_row["correct"] += int(bool(is_correct))

        review.append(
            {
                "question_id": snapshot["stable_question_id"],
                "question_version_id": snapshot["question_version_id"],
                "question_type": snapshot["question_type"],
                "difficulty": snapshot["difficulty"],
                "topic": snapshot["topic"],
                "prompt_en": snapshot["prompt_en"],
                "prompt_te": snapshot["prompt_te"],
                "options": snapshot["options"],
                "selected_option_id": response,
                "correct_option_id": correct_option,
                "is_correct": bool(is_correct),
                "marks_awarded": float(awarded),
                "explanation_en": snapshot["explanations"]["en"],
                "explanation_te": snapshot["explanations"]["te"],
                "option_explanations_en": snapshot["option_explanations"]["en"],
                "option_explanations_te": snapshot["option_explanations"]["te"],
                "source": snapshot["source"],
            }
        )

    maximum = marks_per_question * len(items)
    for topic in topic_stats.values():
        topic["accuracy"] = round(100 * topic["correct"] / topic["total"], 2)
    for row in difficulty_stats.values():
        row["accuracy"] = round(100 * row["correct"] / row["total"], 2)
    return {
        "score": float(score),
        "maximum_score": float(maximum),
        "correct_count": correct,
        "incorrect_count": incorrect,
        "unanswered_count": unanswered,
        "negative_marks": float(negative_marks),
        "attempted_count": correct + incorrect,
        "accuracy": (
            round(100 * correct / (correct + incorrect), 2) if correct + incorrect else 0.0
        ),
        "topic_performance": list(topic_stats.values()),
        "difficulty_performance": list(difficulty_stats.values()),
        "review": review,
    }


__all__ = ["grade_responses", "question_count_for_topics", "select_balanced_questions"]
