"""
ticket-service: Campus Facility Ticketing API (Track B: Containers)

Mahasiswa/staf melaporkan kerusakan fasilitas kampus (AC, listrik, proyektor,
jaringan, dll.), lalu teknisi memperbarui status tiket sampai selesai.

Runs in Docker on Amazon EC2; image stored in Amazon ECR.
Data is stored in SQLite on a Docker volume (/data) so it survives restarts.

Endpoints:
  GET    /health
  POST   /tickets            create
  GET    /tickets            list (optional ?status=OPEN&category=AC)
  GET    /tickets/{id}       read one
  PUT    /tickets/{id}       update (e.g. status -> IN_PROGRESS / RESOLVED)
  DELETE /tickets/{id}       delete
Interactive docs: /docs (Swagger UI)
"""

import os
import socket
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from fastapi import FastAPI, HTTPException, Query, Response
from pydantic import BaseModel, Field

DB_PATH = os.environ.get("DB_PATH", "/data/tickets.db")
APP_VERSION = os.environ.get("APP_VERSION", "v1")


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


COLUMNS = [
    "ticketId", "title", "description", "category", "location", "reporterName",
    "reporterEmail", "priority", "status", "assignee", "createdAt", "updatedAt",
]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    with db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tickets (
                ticketId      INTEGER PRIMARY KEY AUTOINCREMENT,
                title         TEXT NOT NULL,
                description   TEXT NOT NULL DEFAULT '',
                category      TEXT NOT NULL,
                location      TEXT NOT NULL,
                reporterName  TEXT NOT NULL,
                reporterEmail TEXT NOT NULL,
                priority      TEXT NOT NULL DEFAULT 'MEDIUM',
                status        TEXT NOT NULL DEFAULT 'OPEN',
                assignee      TEXT,
                createdAt     TEXT NOT NULL,
                updatedAt     TEXT NOT NULL
            )
            """
        )


def row_to_dict(row: sqlite3.Row) -> dict:
    return {k: row[k] for k in COLUMNS}


def fetch_ticket(conn, ticket_id: int) -> dict:
    row = conn.execute("SELECT * FROM tickets WHERE ticketId = ?", (ticket_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Ticket {ticket_id} not found")
    return row_to_dict(row)


app = FastAPI(
    title="Campus Facility Ticketing: ticket-service",
    version=APP_VERSION,
    description="Laporan kerusakan fasilitas kampus. Track B: Docker on Amazon EC2 + Amazon ECR.",
)


@app.on_event("startup")
def _startup() -> None:
    init_db()


@app.get("/health")
def health():
    with db() as conn:
        count = conn.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
    return {
        "status": "ok",
        "service": "ticket-service",
        "version": APP_VERSION,
        "container": socket.gethostname(),
        "tickets": count,
    }


@app.post("/tickets", status_code=201)
def create_ticket(body: TicketCreate):
    ts = now_iso()
    with db() as conn:
        cur = conn.execute(
            """INSERT INTO tickets (title, description, category, location, reporterName,
                                    reporterEmail, priority, status, createdAt, updatedAt)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'OPEN', ?, ?)""",
            (body.title, body.description, body.category.value, body.location,
             body.reporterName, body.reporterEmail, body.priority.value, ts, ts),
        )
        return fetch_ticket(conn, cur.lastrowid)


@app.get("/tickets")
def list_tickets(status: Optional[Status] = Query(default=None),
                 category: Optional[Category] = Query(default=None)):
    sql, params = "SELECT * FROM tickets WHERE 1=1", []
    if status:
        sql += " AND status = ?"
        params.append(status.value)
    if category:
        sql += " AND category = ?"
        params.append(category.value)
    sql += " ORDER BY ticketId"
    with db() as conn:
        items = [row_to_dict(r) for r in conn.execute(sql, params).fetchall()]
    return {"count": len(items), "items": items}


@app.get("/tickets/{ticket_id}")
def get_ticket(ticket_id: int):
    with db() as conn:
        return fetch_ticket(conn, ticket_id)


@app.put("/tickets/{ticket_id}")
def update_ticket(ticket_id: int, body: TicketUpdate):
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    if not changes:
        raise HTTPException(status_code=400, detail="Nothing to update")
    changes = {k: (v.value if isinstance(v, Enum) else v) for k, v in changes.items()}
    changes["updatedAt"] = now_iso()
    assignments = ", ".join(f"{k} = ?" for k in changes)  # keys come from the Pydantic model only
    with db() as conn:
        fetch_ticket(conn, ticket_id)  # 404 if missing
        conn.execute(f"UPDATE tickets SET {assignments} WHERE ticketId = ?",
                     [*changes.values(), ticket_id])
        return fetch_ticket(conn, ticket_id)


@app.delete("/tickets/{ticket_id}", status_code=204)
def delete_ticket(ticket_id: int):
    with db() as conn:
        fetch_ticket(conn, ticket_id)
        conn.execute("DELETE FROM tickets WHERE ticketId = ?", (ticket_id,))
    return Response(status_code=204)
