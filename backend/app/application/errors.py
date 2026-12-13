class UseCaseError(Exception):
    """用例层错误基类。"""


class NotFoundError(UseCaseError):
    def __init__(self, entity: str, entity_id: str):
        self.entity = entity
        self.entity_id = entity_id
        super().__init__(f"{entity} not found: {entity_id}")


class InvalidMediaError(UseCaseError):
    """媒体文件不可用或不完整（PRD FR-004）。"""
