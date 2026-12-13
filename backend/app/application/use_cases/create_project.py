from app.application.ports import ProjectRepository
from app.domain.projects import Project, ProjectCreate


def create_project(repo: ProjectRepository, data: ProjectCreate) -> Project:
    project = Project(name=data.name, description=data.description)
    return repo.add(project)
