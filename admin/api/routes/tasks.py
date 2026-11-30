from datetime import date, datetime, timezone
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from admin.api.deps import get_db, get_current_user
from admin.schemas import TaskCreate, TaskUpdate, TaskResponse
from shared.models import Task, Project, Client

router = APIRouter(dependencies=[Depends(get_current_user)])


def _check_refs(db: Session, project_id: Optional[UUID], client_id: Optional[UUID]):
    if project_id and not db.query(Project.id).filter(Project.id == project_id).first():
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    if client_id and not db.query(Client.id).filter(Client.id == client_id).first():
        raise HTTPException(status_code=404, detail="Cliente no encontrado")


@router.get("/tasks", response_model=List[TaskResponse])
def list_tasks(
    status: Optional[str] = Query(None),
    project_id: Optional[UUID] = Query(None),
    client_id: Optional[UUID] = Query(None),
    due_from: Optional[date] = Query(None),
    due_to: Optional[date] = Query(None),
    limit: int = Query(500, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    query = db.query(Task)
    if status:
        query = query.filter(Task.status == status)
    if project_id:
        query = query.filter(Task.project_id == project_id)
    if client_id:
        query = query.filter(Task.client_id == client_id)
    if due_from:
        query = query.filter(Task.due_date >= due_from)
    if due_to:
        query = query.filter(Task.due_date <= due_to)
    return query.order_by(Task.position, Task.created_at).offset(offset).limit(limit).all()


@router.post("/tasks", response_model=TaskResponse, status_code=201)
def create_task(data: TaskCreate, db: Session = Depends(get_db)):
    _check_refs(db, data.project_id, data.client_id)
    values = data.model_dump()
    if values.get("due_date") is None:
        values["start_time"] = None
        values["duration_minutes"] = None

    if values.get("position") is None:  # al final de su columna
        last = db.query(func.max(Task.position)).filter(Task.status == data.status).scalar()
        values["position"] = (last or 0) + 1
    # Una tarea de un proyecto de cliente hereda el cliente si no se indicó otro
    if values.get("project_id") and not values.get("client_id"):
        project = db.query(Project).filter(Project.id == values["project_id"]).first()
        values["client_id"] = project.client_id if project else None
    if data.status == "done":
        values["completed_at"] = datetime.now(timezone.utc)

    task = Task(**values)
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


@router.patch("/tasks/{task_id}", response_model=TaskResponse)
def update_task(task_id: UUID, data: TaskUpdate, db: Session = Depends(get_db)):
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Tarea no encontrada")

    changes = data.model_dump(exclude_unset=True)
    if "project_id" in changes or "client_id" in changes:
        _check_refs(db, changes.get("project_id"), changes.get("client_id"))
    if changes.get("title") is None and "title" in changes:
        changes.pop("title")
    if "due_date" in changes and changes["due_date"] is None:
        changes["start_time"] = None
        changes["duration_minutes"] = None

    if "status" in changes and changes["status"] != task.status:
        task.completed_at = datetime.now(timezone.utc) if changes["status"] == "done" else None

    for field, value in changes.items():
        setattr(task, field, value)

    db.commit()
    db.refresh(task)
    return task


@router.delete("/tasks/{task_id}")
def delete_task(task_id: UUID, db: Session = Depends(get_db)):
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Tarea no encontrada")
    db.delete(task)
    db.commit()
    return {"message": "Tarea eliminada"}
