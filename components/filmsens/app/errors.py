"""Typed errors so failures stay visible instead of silently degrading."""


class FilmSensError(Exception):
    code = "filmsens_error"

    def __init__(self, message: str, details: dict | None = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}

    def to_dict(self) -> dict:
        return {"error": self.code, "message": self.message, "details": self.details}


class MediaError(FilmSensError):
    code = "media_error"


class DetectionError(MediaError):
    code = "detection_error"


class ModelError(FilmSensError):
    code = "model_error"


class StorageError(FilmSensError):
    code = "storage_error"


class TaskError(FilmSensError):
    code = "task_error"


class InvalidRequest(FilmSensError):
    code = "invalid_request"
