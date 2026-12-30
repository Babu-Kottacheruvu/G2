"""Student dashboard metrics and performance-aware spaced repetition."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.common.errors import ConflictError, NotFoundError, ValidationError
from app.config.settings import Settings
from app.extensions.database import db
from app.modules.official_syllabus.models import OfficialSyllabusVersion, PublishedSyllabusNode
from app.modules.quizzes.models import AssessmentAttempt
from app.modules.revision.models import (
    StudentRevisionNotification,
    StudentRevisionReview,
    StudentRevisionTask,
)
from app.modules.scheduling.models import (
    ScheduledClass,
    StudentScheduleProgress,
    SyllabusSchedulePlan,
)

DEFAULT_INTERVALS = (1, 3, 7, 14, 30)


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _iso(value: datetime | None) -> str | None:
    return _utc(value).isoformat() if value else None


def _percentage(correct: int, total: int) -> float:
    return round(correct * 100 / total, 2) if total else 0.0


class StudentLearningService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def dashboard(self, profile_id: str, full_name: str | None) -> dict[str, Any]:
        self.sync_revision_tasks(profile_id)
        today = date.today()
        version = self._active_version()
        plan = self._current_plan(version)
        metrics = self._assessment_metrics(profile_id)
        syllabus = self._syllabus_progress(profile_id, version, plan)
        entries, progress_by_entry = self._current_schedule(profile_id, plan)
        completed_entries = [
            entry
            for entry in entries
            if self._is_completed(progress_by_entry.get(str(entry.id)))
        ]
        completed_topic_ids = {
            str(entry.syllabus_topic_id)
            for entry in completed_entries
            if entry.syllabus_topic_id
        }
        open_entries = [
            entry
            for entry in entries
            if entry.activity_type == "topic"
            and str(entry.syllabus_topic_id) not in completed_topic_ids
            and entry.status not in {"cancelled", "draft"}
        ]
        today_classes = [
            self._serialize_class(entry, progress_by_entry.get(str(entry.id)))
            for entry in entries
            if entry.scheduled_date == today and entry.status not in {"cancelled", "draft"}
        ]
        upcoming_classes = [
            self._serialize_class(entry, progress_by_entry.get(str(entry.id)))
            for entry in entries
            if today < entry.scheduled_date <= today + timedelta(days=7)
            and entry.status not in {"cancelled", "draft"}
        ][:5]
        continue_entry = next(
            (entry for entry in open_entries if entry.scheduled_date <= today),
            open_entries[0] if open_entries else None,
        )
        recent_results = self._recent_results(metrics["attempts"])
        revision_tasks = self.list_revision_tasks(profile_id, limit=5)["tasks"]
        activity = self._weekly_activity(profile_id, metrics["attempts"])
        streak = self._learning_streak(profile_id, metrics["attempts"])
        weak_areas = [
            row
            for row in (*metrics["topics"], *metrics["subjects"])
            if row["weak_status"] == "weak"
        ]
        return {
            "student_name": full_name,
            "exam": {
                "date": plan.exam_date.isoformat() if plan else None,
                "days_remaining": max(0, (plan.exam_date - today).days) if plan else None,
            },
            "metrics": {
                **syllabus["summary"],
                **metrics["summary"],
                "study_time_seconds": self._study_time_seconds(profile_id, metrics["attempts"]),
                "learning_streak_days": streak,
            },
            "subjects": syllabus["subjects"],
            "weekly_activity": activity,
            "today_classes": today_classes,
            "upcoming_classes": upcoming_classes,
            "continue_learning": (
                self._serialize_class(
                    continue_entry, progress_by_entry.get(str(continue_entry.id))
                )
                if continue_entry
                else None
            ),
            "recent_quiz_results": recent_results,
            "weak_areas": weak_areas[:6],
            "revision_tasks": revision_tasks,
            "achievements": self._achievements(
                syllabus["summary"], len(metrics["attempts"]), streak, completed_topic_ids
            ),
        }

    def analytics(self, profile_id: str) -> dict[str, Any]:
        attempts_data = self._assessment_metrics(profile_id)
        version = self._active_version()
        plan = self._current_plan(version)
        syllabus = self._syllabus_progress(profile_id, version, plan)
        attempts = attempts_data["attempts"]
        return {
            "metrics": {
                **syllabus["summary"],
                **attempts_data["summary"],
                "study_time_seconds": self._study_time_seconds(profile_id, attempts),
                "learning_streak_days": self._learning_streak(profile_id, attempts),
            },
            "subjects": syllabus["subjects"],
            "topic_performance": attempts_data["topics"],
            "subject_performance": attempts_data["subjects"],
            "weak_areas": [
                row
                for row in (*attempts_data["topics"], *attempts_data["subjects"])
                if row["weak_status"] == "weak"
            ],
            "insufficient_evidence": [
                row
                for row in (*attempts_data["topics"], *attempts_data["subjects"])
                if row["weak_status"] == "insufficient_data"
            ],
            "improvement_over_time": self._recent_results(attempts, limit=50),
            "weekly_activity": self._weekly_activity(profile_id, attempts),
            "mock_performance": attempts_data["mock_performance"],
            "revision_history": self.revision_history(profile_id),
            "weak_area_thresholds": {
                "minimum_answered_questions": self.settings.analytics_weak_min_questions,
                "minimum_assessments": self.settings.analytics_weak_min_assessments,
                "minimum_evidence_confidence": self.settings.analytics_weak_min_confidence,
                "weak_accuracy_threshold": self.settings.analytics_weak_accuracy_threshold,
            },
        }

    def sync_revision_tasks(self, profile_id: str) -> dict[str, Any]:
        version = self._active_version()
        plan = self._current_plan(version)
        if version is None or plan is None:
            return {"created": 0, "tasks": []}

        entries, progress_by_entry = self._current_schedule(profile_id, plan)
        completed = [
            entry
            for entry in entries
            if entry.activity_type == "topic"
            and self._is_completed(progress_by_entry.get(str(entry.id)))
        ]
        revision_data = self._assessment_metrics(profile_id)
        known_nodes = {
            str(row.id): row
            for row in db.session.scalars(
                select(PublishedSyllabusNode).where(
                    PublishedSyllabusNode.version_id == version.id,
                    PublishedSyllabusNode.node_type == "topic",
                )
            )
        }
        existing_tasks = list(
            db.session.scalars(
                select(StudentRevisionTask).where(
                    StudentRevisionTask.profile_id == profile_id,
                    StudentRevisionTask.syllabus_version_id == version.id,
                )
            )
        )
        by_topic: dict[str, list[StudentRevisionTask]] = defaultdict(list)
        for task in existing_tasks:
            by_topic[str(task.topic_node_id)].append(task)
        created = 0
        created_topic_ids: set[str] = set()
        now = datetime.now(UTC)
        for entry in completed:
            if not entry.syllabus_topic_id:
                continue
            topic_id = str(entry.syllabus_topic_id)
            if (
                topic_id in by_topic
                or topic_id not in known_nodes
                or plan.exam_date <= date.today()
            ):
                continue
            stats = revision_data["topic_stats"].get(topic_id, {})
            task = self._create_task(
                profile_id=profile_id,
                version_id=str(version.id),
                topic=known_nodes[topic_id],
                schedule_entry_id=str(entry.id),
                review_number=1,
                interval_days=DEFAULT_INTERVALS[0],
                last_accuracy=stats.get("accuracy"),
                stats=stats,
                exam_date=plan.exam_date,
                reference_date=_utc(
                    progress_by_entry[str(entry.id)].completed_at or now
                ).date(),
            )
            db.session.add(task)
            db.session.flush()
            self._create_notification(profile_id, task, known_nodes[topic_id].title)
            by_topic[topic_id].append(task)
            created += 1
            created_topic_ids.add(topic_id)

        pending = [
            task
            for task in existing_tasks
            if task.status in {"pending", "in_progress"}
        ]
        for task in pending:
            stats = revision_data["topic_stats"].get(str(task.topic_node_id), {})
            stats["days_since_revision"] = max(
                0, (date.today() - _utc(task.created_at).date()).days
            )
            topic = known_nodes.get(str(task.topic_node_id))
            if topic is None:
                continue
            score, reason, priority = self._priority(
                topic,
                stats,
                due_date=_utc(task.due_at).date(),
                exam_date=plan.exam_date,
            )
            adjusted_due_date = self._clamp_to_exam(
                _utc(task.due_at).date(), plan.exam_date
            )
            if adjusted_due_date != _utc(task.due_at).date():
                task.due_at = self._due_datetime(adjusted_due_date)
            task.priority_score = score
            task.priority = priority
            task.reason = reason
            task.last_accuracy = stats.get("accuracy")
            if stats.get("accuracy") is not None and stats["accuracy"] < 60:
                earliest = max(date.today(), _utc(task.due_at).date() - timedelta(days=2))
                task.due_at = self._due_datetime(
                    self._clamp_to_exam(earliest, plan.exam_date)
                )
            notification = db.session.scalar(
                select(StudentRevisionNotification).where(
                    StudentRevisionNotification.task_id == task.id
                )
            )
            if notification and notification.read_at is None:
                notification.scheduled_for = task.due_at

        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            if not created_topic_ids:
                raise
            resolved_topics = {
                str(topic_id)
                for topic_id in db.session.scalars(
                    select(StudentRevisionTask.topic_node_id).where(
                        StudentRevisionTask.profile_id == profile_id,
                        StudentRevisionTask.syllabus_version_id == version.id,
                        StudentRevisionTask.topic_node_id.in_(created_topic_ids),
                    )
                )
            }
            if resolved_topics != created_topic_ids:
                raise
            return {"created": 0, "tasks": self.list_revision_tasks(profile_id)["tasks"]}
        return {"created": created, "tasks": self.list_revision_tasks(profile_id)["tasks"]}

    def list_revision_tasks(
        self,
        profile_id: str,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
        limit: int = 100,
    ) -> dict[str, Any]:
        query = select(StudentRevisionTask).where(
            StudentRevisionTask.profile_id == profile_id,
            StudentRevisionTask.status.in_(("pending", "in_progress")),
        )
        version = self._active_version()
        if version is None:
            return {"tasks": []}
        query = query.where(StudentRevisionTask.syllabus_version_id == version.id)
        if start_date:
            query = query.where(
                StudentRevisionTask.due_at >= self._due_datetime(start_date)
            )
        if end_date:
            query = query.where(
                StudentRevisionTask.due_at < self._due_datetime(end_date + timedelta(days=1))
            )
        tasks = list(
            db.session.scalars(
                query.order_by(
                    StudentRevisionTask.due_at,
                    StudentRevisionTask.priority_score.desc(),
                )
                .limit(limit)
            )
        )
        topic_ids = {str(task.topic_node_id) for task in tasks}
        topics = {
            str(topic.id): topic
            for topic in db.session.scalars(
                select(PublishedSyllabusNode).where(PublishedSyllabusNode.id.in_(topic_ids or {""}))
            )
        }
        return {
            "tasks": [
                self._serialize_task(task, topics.get(str(task.topic_node_id)))
                for task in tasks
            ]
        }

    def complete_revision(
        self,
        profile_id: str,
        task_id: str,
        *,
        assessment_attempt_id: str | None,
    ) -> dict[str, Any]:
        task = db.session.scalar(
            select(StudentRevisionTask)
            .where(
                StudentRevisionTask.id == task_id,
                StudentRevisionTask.profile_id == profile_id,
            )
            .with_for_update()
        )
        if task is None:
            raise NotFoundError("Revision task not found")
        if task.status not in {"pending", "in_progress"}:
            raise ConflictError("Revision task is no longer pending")
        if task.status != "in_progress" or task.started_at is None:
            raise ConflictError("Start this revision task before marking it reviewed")
        topic = db.session.get(PublishedSyllabusNode, task.topic_node_id)
        if topic is None:
            raise NotFoundError("Syllabus topic for revision task was not found")
        accuracy = self._review_accuracy(
            profile_id, str(task.topic_node_id), assessment_attempt_id
        )
        now = datetime.now(UTC)
        duration_seconds = min(
            14_400,
            max(0, int((now - _utc(task.started_at)).total_seconds())),
        )
        task.status = "completed"
        task.completed_at = now
        task.last_accuracy = accuracy
        db.session.add(
            StudentRevisionReview(
                profile_id=profile_id,
                task_id=str(task.id),
                syllabus_version_id=str(task.syllabus_version_id),
                topic_node_id=str(task.topic_node_id),
                assessment_attempt_id=assessment_attempt_id,
                review_number=task.review_number,
                accuracy=accuracy,
                duration_seconds=duration_seconds,
                reviewed_at=now,
            )
        )
        notification = db.session.scalar(
            select(StudentRevisionNotification).where(
                StudentRevisionNotification.task_id == task.id
            )
        )
        if notification and notification.read_at is None:
            notification.read_at = now

        plan = self._current_plan(
            db.session.get(OfficialSyllabusVersion, task.syllabus_version_id)
        )
        next_task: StudentRevisionTask | None = None
        if plan and task.review_number < len(DEFAULT_INTERVALS):
            next_review = task.review_number + 1
            next_interval = DEFAULT_INTERVALS[next_review - 1]
            if accuracy is not None and accuracy < 60:
                next_review = 1
                next_interval = 1
            elif accuracy is not None and accuracy < 80:
                next_interval = max(1, round(next_interval * 0.75))
            due_date = self._clamp_to_exam(
                date.today() + timedelta(days=next_interval), plan.exam_date
            )
            if due_date >= date.today() and plan.exam_date >= date.today():
                stats = self._assessment_metrics(profile_id)["topic_stats"].get(
                    str(task.topic_node_id), {}
                )
                next_task = self._create_task(
                    profile_id=profile_id,
                    version_id=str(task.syllabus_version_id),
                    topic=topic,
                    schedule_entry_id=task.schedule_entry_id,
                    review_number=next_review,
                    interval_days=next_interval,
                    last_accuracy=accuracy,
                    stats=stats,
                    exam_date=plan.exam_date,
                    reference_date=date.today(),
                )
                db.session.add(next_task)
                db.session.flush()
                self._create_notification(profile_id, next_task, topic.title)
        db.session.commit()
        return {
            "review": {
                "id": str(db.session.scalar(
                    select(StudentRevisionReview.id)
                    .where(StudentRevisionReview.task_id == task.id)
                    .order_by(StudentRevisionReview.reviewed_at.desc())
                    .limit(1)
                )),
                "topic_id": str(task.topic_node_id),
                "accuracy": float(accuracy) if accuracy is not None else None,
                "duration_seconds": duration_seconds,
                "reviewed_at": now.isoformat(),
            },
            "next_task": self._serialize_task(next_task, topic) if next_task else None,
        }

    def start_revision(self, profile_id: str, task_id: str) -> dict[str, Any]:
        task = db.session.scalar(
            select(StudentRevisionTask)
            .where(
                StudentRevisionTask.id == task_id,
                StudentRevisionTask.profile_id == profile_id,
            )
            .with_for_update()
        )
        if task is None:
            raise NotFoundError("Revision task not found")
        if task.status == "in_progress" and task.started_at is not None:
            return {"id": str(task.id), "status": task.status, "started_at": _iso(task.started_at)}
        if task.status != "pending":
            raise ConflictError("Revision task is no longer pending")
        task.status = "in_progress"
        task.started_at = datetime.now(UTC)
        db.session.commit()
        return {"id": str(task.id), "status": task.status, "started_at": _iso(task.started_at)}

    def revision_history(self, profile_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
        reviews = list(
            db.session.scalars(
                select(StudentRevisionReview)
                .where(StudentRevisionReview.profile_id == profile_id)
                .order_by(StudentRevisionReview.reviewed_at.desc())
                .limit(limit)
            )
        )
        topic_ids = {str(review.topic_node_id) for review in reviews}
        topics = {
            str(topic.id): topic
            for topic in db.session.scalars(
                select(PublishedSyllabusNode).where(PublishedSyllabusNode.id.in_(topic_ids or {""}))
            )
        }
        return [
            {
                "id": str(review.id),
                "topic_id": str(review.topic_node_id),
                "topic_title": (
                    topics[str(review.topic_node_id)].title
                    if str(review.topic_node_id) in topics
                    else "Syllabus topic"
                ),
                "review_number": review.review_number,
                "accuracy": float(review.accuracy) if review.accuracy is not None else None,
                "duration_seconds": review.duration_seconds,
                "reviewed_at": _iso(review.reviewed_at),
            }
            for review in reviews
        ]

    def revision_notifications(self, profile_id: str) -> dict[str, Any]:
        now = datetime.now(UTC)
        notifications = list(
            db.session.scalars(
                select(StudentRevisionNotification)
                .where(
                    StudentRevisionNotification.profile_id == profile_id,
                    StudentRevisionNotification.scheduled_for <= now,
                )
                .order_by(StudentRevisionNotification.scheduled_for.desc())
                .limit(50)
            )
        )
        return {
            "notifications": [
                {
                    "id": str(item.id),
                    "task_id": str(item.task_id),
                    "title": item.title,
                    "body": item.body,
                    "scheduled_for": _iso(item.scheduled_for),
                    "is_read": item.read_at is not None,
                }
                for item in notifications
            ]
        }

    def mark_notification_read(self, profile_id: str, notification_id: str) -> dict[str, Any]:
        notification = db.session.scalar(
            select(StudentRevisionNotification).where(
                StudentRevisionNotification.id == notification_id,
                StudentRevisionNotification.profile_id == profile_id,
            )
        )
        if notification is None:
            raise NotFoundError("Revision notification not found")
        notification.read_at = datetime.now(UTC)
        db.session.commit()
        return {"id": str(notification.id), "is_read": True}

    def _assessment_metrics(self, profile_id: str) -> dict[str, Any]:
        attempts = list(
            db.session.scalars(
                select(AssessmentAttempt)
                .where(
                    AssessmentAttempt.profile_id == profile_id,
                    AssessmentAttempt.status.in_(("submitted", "expired")),
                )
                .order_by(AssessmentAttempt.submitted_at.asc())
            )
        )
        topics: dict[str, dict[str, Any]] = {}
        subjects: dict[str, dict[str, Any]] = {}
        mocks: list[dict[str, Any]] = []
        total_correct = total_incorrect = total_unanswered = 0
        score_percentages: list[float] = []
        for attempt in attempts:
            snapshot = attempt.result_snapshot or {}
            total_correct += int(attempt.correct_count or 0)
            total_incorrect += int(attempt.incorrect_count or 0)
            total_unanswered += int(attempt.unanswered_count or 0)
            if attempt.maximum_score:
                score_percentages.append(
                    round(float(attempt.score or 0) * 100 / float(attempt.maximum_score), 2)
                )
            if attempt.definition_snapshot.get("kind") in {
                "screening",
                "mains_paper_i",
                "mains_paper_ii",
            }:
                mocks.append(
                    {
                        "attempt_id": str(attempt.id),
                        "assessment_title": attempt.definition_snapshot.get(
                            "title", "Mock examination"
                        ),
                        "kind": attempt.definition_snapshot.get("kind"),
                        "submitted_at": _iso(attempt.submitted_at),
                        "score": float(attempt.score or 0),
                        "maximum_score": float(attempt.maximum_score),
                        "score_percent": (
                            round(float(attempt.score or 0) * 100 / float(attempt.maximum_score), 2)
                            if attempt.maximum_score
                            else 0.0
                        ),
                        "correct_count": int(attempt.correct_count or 0),
                        "incorrect_count": int(attempt.incorrect_count or 0),
                    }
                )
            for item in snapshot.get("review", []):
                if item.get("selected_option_id") is None:
                    continue
                topic_info = item.get("topic") or {}
                topic_id = topic_info.get("id")
                subject_id = topic_info.get("subject_id")
                if not topic_id or not subject_id:
                    continue
                correct = bool(item.get("is_correct"))
                for table, entity_id, title, prefix in (
                    (topics, topic_id, topic_info.get("title", "Syllabus topic"), "topic"),
                    (
                        subjects,
                        subject_id,
                        topic_info.get("subject_title", "Syllabus subject"),
                        "subject",
                    ),
                ):
                    row = table.setdefault(
                        entity_id,
                        {
                            f"{prefix}_id": entity_id,
                            f"{prefix}_title": title,
                            "total": 0,
                            "correct": 0,
                            "incorrect": 0,
                            "assessment_ids": set(),
                            "incorrect_by_question": defaultdict(int),
                        },
                    )
                    row["total"] += 1
                    row["correct"] += int(correct)
                    row["incorrect"] += int(not correct)
                    row["assessment_ids"].add(str(attempt.id))
                    if not correct:
                        row["incorrect_by_question"][item["question_id"]] += 1
        topic_stats: dict[str, dict[str, Any]] = {}
        for kind, table in (("topic", topics), ("subject", subjects)):
            for entity_id, row in table.items():
                row["entity_type"] = kind
                row["accuracy"] = _percentage(row["correct"], row["total"])
                row["assessment_count"] = len(row["assessment_ids"])
                row["repeated_incorrect_answers"] = sum(
                    max(0, count - 1) for count in row["incorrect_by_question"].values()
                )
                weak_status, confidence = self._weak_status(row)
                row["weak_status"] = weak_status
                row["evidence_confidence"] = confidence
                row.pop("assessment_ids")
                row.pop("incorrect_by_question")
                if kind == "topic":
                    topic_stats[entity_id] = row
        return {
            "attempts": attempts,
            "topics": sorted(
                topics.values(), key=lambda row: (row["accuracy"], row["topic_title"])
            ),
            "subjects": sorted(
                subjects.values(), key=lambda row: (row["accuracy"], row["subject_title"])
            ),
            "topic_stats": topic_stats,
            "mock_performance": mocks,
            "summary": {
                "assessment_count": len(attempts),
                "average_quiz_score_percent": (
                    round(sum(score_percentages) / len(score_percentages), 2)
                    if score_percentages
                    else None
                ),
                "correct_answers": total_correct,
                "incorrect_answers": total_incorrect,
                "unanswered_questions": total_unanswered,
                "answered_questions": total_correct + total_incorrect,
                "average_mock_score_percent": (
                    round(sum(item["score_percent"] for item in mocks) / len(mocks), 2)
                    if mocks
                    else None
                ),
            },
        }

    def _weak_status(self, stats: dict[str, Any]) -> tuple[str, float]:
        question_confidence = min(
            1.0, stats["total"] / self.settings.analytics_weak_min_questions
        )
        assessment_confidence = min(
            1.0, stats["assessment_count"] / self.settings.analytics_weak_min_assessments
        )
        confidence = round(question_confidence * assessment_confidence, 2)
        sufficient = (
            stats["total"] >= self.settings.analytics_weak_min_questions
            and stats["assessment_count"] >= self.settings.analytics_weak_min_assessments
            and confidence >= self.settings.analytics_weak_min_confidence
        )
        if not sufficient:
            return "insufficient_data", confidence
        if stats["accuracy"] < self.settings.analytics_weak_accuracy_threshold:
            return "weak", confidence
        return "steady", confidence

    def _syllabus_progress(
        self,
        profile_id: str,
        version: OfficialSyllabusVersion | None,
        plan: SyllabusSchedulePlan | None,
    ) -> dict[str, Any]:
        if version is None:
            return {
                "summary": {
                    "completed_topics": 0,
                    "pending_topics": 0,
                    "syllabus_topic_count": 0,
                    "syllabus_coverage_percent": 0.0,
                },
                "subjects": [],
            }
        nodes = list(
            db.session.scalars(
                select(PublishedSyllabusNode).where(PublishedSyllabusNode.version_id == version.id)
            )
        )
        node_by_id = {str(node.id): node for node in nodes}
        topics = [node for node in nodes if node.node_type == "topic"]
        subjects = [node for node in nodes if node.node_type == "subject"]
        completed_ids: set[str] = set()
        if plan:
            entries, progress = self._current_schedule(profile_id, plan)
            completed_ids = {
                str(entry.syllabus_topic_id)
                for entry in entries
                if entry.activity_type == "topic"
                and entry.syllabus_topic_id
                and self._is_completed(progress.get(str(entry.id)))
            }
        totals: dict[str, int] = defaultdict(int)
        done: dict[str, int] = defaultdict(int)
        for topic in topics:
            subject_id = self._subject_ancestor(topic, node_by_id)
            if subject_id:
                totals[subject_id] += 1
                done[subject_id] += int(str(topic.id) in completed_ids)
        subject_rows = [
            {
                "subject_id": str(subject.id),
                "subject_title": subject.title,
                "topic_count": totals[str(subject.id)],
                "completed_topics": done[str(subject.id)],
                "pending_topics": totals[str(subject.id)] - done[str(subject.id)],
                "coverage_percent": _percentage(done[str(subject.id)], totals[str(subject.id)]),
            }
            for subject in subjects
        ]
        completed = sum(str(topic.id) in completed_ids for topic in topics)
        return {
            "summary": {
                "completed_topics": completed,
                "pending_topics": len(topics) - completed,
                "syllabus_topic_count": len(topics),
                "syllabus_coverage_percent": _percentage(completed, len(topics)),
            },
            "subjects": sorted(subject_rows, key=lambda row: row["subject_title"]),
        }

    def _current_schedule(
        self, profile_id: str, plan: SyllabusSchedulePlan | None
    ) -> tuple[list[ScheduledClass], dict[str, StudentScheduleProgress]]:
        if plan is None:
            return [], {}
        entries = list(
            db.session.scalars(
                select(ScheduledClass)
                .where(
                    ScheduledClass.schedule_plan_id == plan.id,
                    ScheduledClass.status.notin_(("cancelled", "draft")),
                )
                .order_by(ScheduledClass.scheduled_date, ScheduledClass.start_time)
            )
        )
        entry_ids = [str(entry.id) for entry in entries]
        progress = {
            str(row.schedule_entry_id): row
            for row in db.session.scalars(
                select(StudentScheduleProgress).where(
                    StudentScheduleProgress.profile_id == profile_id,
                    StudentScheduleProgress.schedule_entry_id.in_(entry_ids or [""]),
                )
            )
        }
        return entries, progress

    def _current_plan(
        self, version: OfficialSyllabusVersion | None
    ) -> SyllabusSchedulePlan | None:
        if version is None:
            return None
        return db.session.scalar(
            select(SyllabusSchedulePlan).where(
                SyllabusSchedulePlan.syllabus_version_id == version.id,
                SyllabusSchedulePlan.is_current.is_(True),
                SyllabusSchedulePlan.status == "published",
                SyllabusSchedulePlan.learning_path == "group2",
                SyllabusSchedulePlan.cohort == "default",
            )
        )

    @staticmethod
    def _active_version() -> OfficialSyllabusVersion | None:
        return db.session.scalar(
            select(OfficialSyllabusVersion).where(
                OfficialSyllabusVersion.is_current.is_(True),
                OfficialSyllabusVersion.status == "approved",
            )
        )

    @staticmethod
    def _is_completed(progress: StudentScheduleProgress | None) -> bool:
        return bool(
            progress
            and progress.status == "completed"
            and progress.completion_confirmed
            and progress.completed_at
        )

    @staticmethod
    def _subject_ancestor(
        node: PublishedSyllabusNode,
        node_by_id: dict[str, PublishedSyllabusNode],
    ) -> str | None:
        parent_id = str(node.parent_id) if node.parent_id else None
        while parent_id:
            parent = node_by_id.get(parent_id)
            if parent is None:
                return None
            if parent.node_type == "subject":
                return str(parent.id)
            parent_id = str(parent.parent_id) if parent.parent_id else None
        return None

    @staticmethod
    def _serialize_class(
        entry: ScheduledClass,
        progress: StudentScheduleProgress | None,
    ) -> dict[str, Any]:
        return {
            "id": str(entry.id),
            "title": entry.title or "Scheduled class",
            "activity_type": entry.activity_type,
            "topic_id": str(entry.syllabus_topic_id) if entry.syllabus_topic_id else None,
            "subject_id": str(entry.subject_id) if entry.subject_id else None,
            "scheduled_date": entry.scheduled_date.isoformat(),
            "start_time": entry.start_time.isoformat() if entry.start_time else None,
            "duration_minutes": entry.duration_minutes,
            "status": progress.status if progress else entry.status,
            "completed_at": _iso(progress.completed_at) if progress else None,
        }

    def _weekly_activity(
        self, profile_id: str, attempts: list[AssessmentAttempt]
    ) -> list[dict[str, Any]]:
        today = date.today()
        start = today - timedelta(days=6)
        rows = {
            (start + timedelta(days=index)).isoformat(): {
                "date": (start + timedelta(days=index)).isoformat(),
                "lessons_completed": 0,
                "assessments_completed": 0,
                "revision_reviews": 0,
                "study_time_seconds": 0,
            }
            for index in range(7)
        }
        for attempt in attempts:
            if not attempt.submitted_at:
                continue
            key = _utc(attempt.submitted_at).date().isoformat()
            if key in rows:
                rows[key]["assessments_completed"] += 1
                rows[key]["study_time_seconds"] += int(attempt.time_spent_seconds or 0)
        progress_rows = db.session.execute(
            select(StudentScheduleProgress.completed_at)
            .join(
                ScheduledClass,
                ScheduledClass.id == StudentScheduleProgress.schedule_entry_id,
            )
            .where(
                StudentScheduleProgress.profile_id == profile_id,
                StudentScheduleProgress.status == "completed",
                StudentScheduleProgress.completion_confirmed.is_(True),
                StudentScheduleProgress.completed_at.is_not(None),
                ScheduledClass.activity_type == "topic",
                StudentScheduleProgress.completed_at
                >= datetime.combine(start, time.min, tzinfo=UTC),
            )
        )
        for (completed_at,) in progress_rows:
            key = _utc(completed_at).date().isoformat()
            if key in rows:
                rows[key]["lessons_completed"] += 1
        reviews = list(
            db.session.scalars(
                select(StudentRevisionReview).where(
                    StudentRevisionReview.profile_id == profile_id,
                    StudentRevisionReview.reviewed_at
                    >= datetime.combine(start, time.min, tzinfo=UTC),
                )
            )
        )
        for review in reviews:
            key = _utc(review.reviewed_at).date().isoformat()
            if key in rows:
                rows[key]["revision_reviews"] += 1
                rows[key]["study_time_seconds"] += review.duration_seconds
        return list(rows.values())

    def _recent_results(
        self, attempts: list[AssessmentAttempt], *, limit: int = 5
    ) -> list[dict[str, Any]]:
        output = []
        for attempt in reversed(attempts[-limit:]):
            if not attempt.submitted_at:
                continue
            output.append(
                {
                    "attempt_id": str(attempt.id),
                    "assessment_title": attempt.definition_snapshot.get("title", "Assessment"),
                    "kind": attempt.definition_snapshot.get("kind"),
                    "submitted_at": _iso(attempt.submitted_at),
                    "score": float(attempt.score or 0),
                    "maximum_score": float(attempt.maximum_score),
                    "accuracy": (attempt.result_snapshot or {}).get("accuracy", 0),
                    "correct_count": int(attempt.correct_count or 0),
                    "incorrect_count": int(attempt.incorrect_count or 0),
                }
            )
        return output

    def _study_time_seconds(
        self, profile_id: str, attempts: list[AssessmentAttempt]
    ) -> int:
        review_seconds = db.session.scalar(
            select(db.func.coalesce(db.func.sum(StudentRevisionReview.duration_seconds), 0)).where(
                StudentRevisionReview.profile_id == profile_id
            )
        )
        return sum(int(attempt.time_spent_seconds or 0) for attempt in attempts) + int(
            review_seconds or 0
        )

    def _learning_streak(self, profile_id: str, attempts: list[AssessmentAttempt]) -> int:
        active_dates = {
            _utc(attempt.submitted_at).date()
            for attempt in attempts
            if attempt.submitted_at is not None
        }
        active_dates.update(
            _utc(review.reviewed_at).date()
            for review in db.session.scalars(
                select(StudentRevisionReview).where(
                    StudentRevisionReview.profile_id == profile_id
                )
            )
        )
        for progress in db.session.scalars(
            select(StudentScheduleProgress).where(
                StudentScheduleProgress.profile_id == profile_id,
                StudentScheduleProgress.status == "completed",
                StudentScheduleProgress.completion_confirmed.is_(True),
                StudentScheduleProgress.completed_at.is_not(None),
            )
        ):
            active_dates.add(_utc(progress.completed_at).date())
        day = date.today()
        if day not in active_dates:
            day -= timedelta(days=1)
        streak = 0
        while day in active_dates:
            streak += 1
            day -= timedelta(days=1)
        return streak

    @staticmethod
    def _achievements(
        syllabus: dict[str, Any],
        attempt_count: int,
        streak: int,
        completed_topic_ids: set[str],
    ) -> list[dict[str, str]]:
        achievements: list[dict[str, str]] = []
        if completed_topic_ids:
            achievements.append({"id": "first-topic", "title": "First topic completed"})
        coverage = syllabus["syllabus_coverage_percent"]
        for threshold in (25, 50, 100):
            if syllabus["syllabus_topic_count"] and coverage >= threshold:
                achievements.append(
                    {"id": f"coverage-{threshold}", "title": f"{threshold}% syllabus coverage"}
                )
        if attempt_count:
            achievements.append({"id": "first-assessment", "title": "First assessment completed"})
        if streak >= 7:
            achievements.append({"id": "week-streak", "title": "Seven-day learning streak"})
        return achievements

    def _create_task(
        self,
        *,
        profile_id: str,
        version_id: str,
        topic: PublishedSyllabusNode,
        schedule_entry_id: str | None,
        review_number: int,
        interval_days: int,
        last_accuracy: float | None,
        stats: dict[str, Any],
        exam_date: date,
        reference_date: date,
    ) -> StudentRevisionTask:
        due_date = self._clamp_to_exam(reference_date + timedelta(days=interval_days), exam_date)
        score, reason, priority = self._priority(
            topic,
            stats,
            due_date=due_date,
            exam_date=exam_date,
        )
        task = StudentRevisionTask(
            profile_id=profile_id,
            syllabus_version_id=version_id,
            topic_node_id=str(topic.id),
            schedule_entry_id=schedule_entry_id,
            review_number=review_number,
            interval_days=interval_days,
            due_at=self._due_datetime(due_date),
            priority=priority,
            priority_score=score,
            last_accuracy=last_accuracy,
            reason=reason,
        )
        return task

    def _priority(
        self,
        topic: PublishedSyllabusNode,
        stats: dict[str, Any],
        *,
        due_date: date,
        exam_date: date,
    ) -> tuple[float, str, str]:
        today = date.today()
        accuracy = stats.get("accuracy")
        score = 15.0
        reasons: list[str] = []
        if accuracy is not None:
            score += (100 - accuracy) * 0.45
            if accuracy < 60:
                reasons.append("Low accuracy")
        if stats.get("repeated_incorrect_answers", 0) >= 2:
            score += 15
            reasons.append("Repeated incorrect answers")
        days_since_revision = stats.get("days_since_revision", 0)
        if days_since_revision >= 14:
            score += min(20, (days_since_revision - 7) * 0.8)
            reasons.append("Long time since last review")
        overdue_days = max(0, (today - due_date).days)
        if overdue_days:
            score += min(30, overdue_days * 3)
            reasons.append("Overdue")
        metadata = topic.node_metadata if isinstance(topic.node_metadata, dict) else {}
        if metadata.get("is_high_yield") is True:
            score += 15
            reasons.append("High-yield topic")
        weightage = metadata.get("weightage_percent")
        if isinstance(weightage, int | float):
            score += min(10, max(0, float(weightage)) * 0.2)
            if float(weightage) >= 10:
                reasons.append("Higher syllabus weightage")
        exam_days = (exam_date - today).days
        if 0 <= exam_days <= 30:
            score += (30 - exam_days) * 0.5
            reasons.append("Examination approaching")
        if not reasons:
            reasons.append("Scheduled spaced repetition")
        priority = "high" if score >= 55 else "medium" if score >= 30 else "low"
        return round(score, 2), ", ".join(reasons), priority

    def _review_accuracy(
        self,
        profile_id: str,
        topic_id: str,
        attempt_id: str | None,
    ) -> float | None:
        if attempt_id:
            attempt = db.session.scalar(
                select(AssessmentAttempt).where(
                    AssessmentAttempt.id == attempt_id,
                    AssessmentAttempt.profile_id == profile_id,
                    AssessmentAttempt.status.in_(("submitted", "expired")),
                )
            )
            if attempt is None:
                raise ValidationError("Revision assessment must be a completed owned attempt")
            relevant = [
                item
                for item in (attempt.result_snapshot or {}).get("review", [])
                if item.get("topic", {}).get("id") == topic_id
                and item.get("selected_option_id") is not None
            ]
            if not relevant:
                raise ValidationError(
                    "Selected assessment attempt has no answered question for this topic"
                )
            return _percentage(
                sum(bool(item.get("is_correct")) for item in relevant), len(relevant)
            )
        return self._assessment_metrics(profile_id)["topic_stats"].get(topic_id, {}).get("accuracy")

    @staticmethod
    def _clamp_to_exam(due_date: date, exam_date: date) -> date:
        return min(due_date, exam_date - timedelta(days=1)) if exam_date > date.min else due_date

    @staticmethod
    def _due_datetime(due_date: date) -> datetime:
        return datetime.combine(due_date, time(hour=9), tzinfo=UTC)

    def _create_notification(
        self,
        profile_id: str,
        task: StudentRevisionTask,
        topic_title: str,
    ) -> None:
        db.session.add(
            StudentRevisionNotification(
                profile_id=profile_id,
                task_id=str(task.id),
                title=f"Revision due: {topic_title}",
                body=f"Review {topic_title} (review {task.review_number} of 5).",
                scheduled_for=task.due_at,
            )
        )

    def _serialize_task(
        self,
        task: StudentRevisionTask,
        topic: PublishedSyllabusNode | None,
    ) -> dict[str, Any]:
        return {
            "id": str(task.id),
            "topic_id": str(task.topic_node_id),
            "topic_title": topic.title if topic else "Syllabus topic",
            "review_number": task.review_number,
            "interval_days": task.interval_days,
            "due_at": _iso(task.due_at),
            "started_at": _iso(task.started_at),
            "priority": task.priority,
            "priority_score": float(task.priority_score),
            "last_accuracy": (
                float(task.last_accuracy) if task.last_accuracy is not None else None
            ),
            "reason": task.reason,
            "status": task.status,
        }

