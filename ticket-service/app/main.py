"""
ticket-service: Campus Facility Ticketing API (Track B: Containers)

Mahasiswa/staf melaporkan kerusakan fasilitas kampus (AC, listrik, proyektor,
jaringan, dll.), lalu teknisi memperbarui status tiket sampai selesai.

Runs in Docker on Amazon EC2; image stored in Amazon ECR.
Data is stored in Amazon RDS MySQL (DB_HOST set) or, as a local fallback, in SQLite (/data).

Endpoints:
  GET    /health
  POST   /tickets            create
  GET    /tickets            list (optional ?status=OPEN&category=AC)
  GET    /tickets/{id}       read one
  PUT    /tickets/{id}       update (e.g. status -> IN_PROGRESS / RESOLVED)
  DELETE /tickets/{id}       delete
Interactive docs: /docs (Swagger UI)
"""

import logging
import os
import socket
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, insert, select, text, update

from . import db as database
from .db import COLUMNS, tickets

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

APP_VERSION = os.environ.get("APP_VERSION", "v2")


class Category(str, Enum):
    AC = "AC"
    LISTRIK = "LISTRIK"
    JARINGAN = "JARINGAN"
    PROYEKTOR = "PROYEKTOR"
    FURNITUR = "FURNITUR"
    LAINNYA = "LAINNYA"


class Priority(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class Status(str, Enum):
    OPEN = "OPEN"
    IN_PROGRESS = "IN_PROGRESS"
    RESOLVED = "RESOLVED"
    CLOSED = "CLOSED"


class TicketCreate(BaseModel):
    title: str = Field(min_length=3, max_length=120, examples=["AC ruang 2.3 tidak dingin"])
    description: str = Field(default="", max_length=1000)
    category: Category
    location: str = Field(min_length=2, max_length=120, examples=["Gedung SGLC, Ruang 2.3"])
    reporterName: str = Field(min_length=2, max_length=120)
    reporterEmail: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=160)
    priority: Priority = Priority.MEDIUM


class TicketUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=120)
    description: Optional[str] = Field(default=None, max_length=1000)
    category: Optional[Category] = None
    location: Optional[str] = Field(default=None, min_length=2, max_length=120)
    priority: Optional[Priority] = None
    status: Optional[Status] = None
    assignee: Optional[str] = Field(default=None, max_length=120)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def row_to_dict(row) -> dict:
    m = row._mapping
    return {k: m[k] for k in COLUMNS}


def fetch_ticket(conn, ticket_id: int) -> dict:
    row = conn.execute(select(tickets).where(tickets.c.ticketId == ticket_id)).first()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Ticket {ticket_id} not found")
    return row_to_dict(row)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.engine = database.init_db()  # fails fast on bad config; retries while DB is unreachable
    yield
    app.state.engine.dispose()


app = FastAPI(
    title="Campus Facility Ticketing: ticket-service",
    version=APP_VERSION,
    description="Laporan kerusakan fasilitas kampus. Track B: Docker on Amazon EC2 + Amazon ECR + Amazon RDS MySQL.",
    lifespan=lifespan,
)


@app.get("/health")
def health(request: Request):
    backend = database.backend_name()
    info = {
        "service": "ticket-service",
        "version": APP_VERSION,
        "container": socket.gethostname(),
        "database": backend,
    }
    try:
        with request.app.state.engine.connect() as conn:
            count = conn.execute(select(func.count()).select_from(tickets)).scalar_one()
            if backend == "mysql":
                row = conn.execute(text("SHOW SESSION STATUS LIKE 'Ssl_cipher'")).first()
                info["db_tls_cipher"] = (row[1] or "") if row else ""
    except Exception as exc:  # noqa: BLE001 - report degraded instead of crashing
        return JSONResponse(
            status_code=503,
            content={"status": "degraded", **info, "error": f"database unavailable ({type(exc).__name__})"},
        )
    return {"status": "ok", **info, "tickets": count}


@app.post("/tickets", status_code=201)
def create_ticket(body: TicketCreate, request: Request):
    ts = now_iso()
    with request.app.state.engine.begin() as conn:
        res = conn.execute(insert(tickets).values(
            title=body.title, description=body.description, category=body.category.value,
            location=body.location, reporterName=body.reporterName,
            reporterEmail=body.reporterEmail, priority=body.priority.value,
            status="OPEN", createdAt=ts, updatedAt=ts,
        ))
        return fetch_ticket(conn, res.inserted_primary_key[0])


@app.get("/tickets")
def list_tickets(request: Request,
                 status: Optional[Status] = Query(default=None),
                 category: Optional[Category] = Query(default=None)):
    stmt = select(tickets).order_by(tickets.c.ticketId)
    if status:
        stmt = stmt.where(tickets.c.status == status.value)
    if category:
        stmt = stmt.where(tickets.c.category == category.value)
    with request.app.state.engine.connect() as conn:
        items = [row_to_dict(r) for r in conn.execute(stmt)]
    return {"count": len(items), "items": items}


@app.get("/tickets/{ticket_id}")
def get_ticket(ticket_id: int, request: Request):
    with request.app.state.engine.connect() as conn:
        return fetch_ticket(conn, ticket_id)


@app.put("/tickets/{ticket_id}")
def update_ticket(ticket_id: int, body: TicketUpdate, request: Request):
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    if not changes:
        raise HTTPException(status_code=400, detail="Nothing to update")
    changes = {k: (v.value if isinstance(v, Enum) else v) for k, v in changes.items()}
    changes["updatedAt"] = now_iso()
    with request.app.state.engine.begin() as conn:
        fetch_ticket(conn, ticket_id)  # 404 if missing
        conn.execute(update(tickets).where(tickets.c.ticketId == ticket_id).values(**changes))
        return fetch_ticket(conn, ticket_id)


@app.delete("/tickets/{ticket_id}", status_code=204)
def delete_ticket(ticket_id: int, request: Request):
    with request.app.state.engine.begin() as conn:
        fetch_ticket(conn, ticket_id)
        conn.execute(delete(tickets).where(tickets.c.ticketId == ticket_id))
    return Response(status_code=204)
