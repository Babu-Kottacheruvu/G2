"""Official APPSC notification extraction and syllabus publication module."""

from app.modules.official_syllabus.classifier import GroqSyllabusClassifier, SyllabusClassifier
from app.modules.official_syllabus.models import (  # noqa: F401 - register ORM metadata
    ExtractionRun,
    ExtractionWarning,
    OfficialNotification,
    OfficialNotificationPage,
    OfficialSyllabusVersion,
    PublishedSyllabusNode,
    SyllabusNode,
)
from app.modules.official_syllabus.service import NotificationExtractionService
from app.modules.official_syllabus.storage import (
    LocalPrivateStorage,
    PrivateDocumentStorage,
    SupabasePrivateStorage,
)

__all__ = [
    "GroqSyllabusClassifier",
    "LocalPrivateStorage",
    "NotificationExtractionService",
    "PrivateDocumentStorage",
    "SupabasePrivateStorage",
    "SyllabusClassifier",
]
