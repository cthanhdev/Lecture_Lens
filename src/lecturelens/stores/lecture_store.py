"""
LectureStore Deep Module: Persistent storage for `core.lectures`
across InMemory, PostgreSQL, and Composite adapters.
"""
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import logging
from typing import Any, Protocol, runtime_checkable
from uuid import UUID, uuid4

from lecturelens.api.schemas import LectureResponse
from lecturelens.stores.chunk_store import _to_dict, _to_uuid

logger = logging.getLogger("lecturelens.lecture_store")


@runtime_checkable
class LectureStoreProtocol(Protocol):
    """Seam for lecture metadata persistence (`core.lectures`)."""

    def create(
        self,
        *,
        title: str,
        original_filename: str,
        file_extension: str,
        language: str = "vi",
        lecture_id: UUID | None = None,
        latest_job_id: UUID | None = None,
        status: str = "QUEUED",
        metadata: dict | None = None,
    ) -> LectureResponse: ...

    def get(self, lecture_id: UUID) -> LectureResponse | None: ...

    def list(
        self,
        *,
        limit: int = 20,
        offset: int = 0,
        status: str | None = None,
    ) -> tuple[list[LectureResponse], int]: ...

    def update_status(
        self,
        lecture_id: UUID,
        status: str,
        *,
        duration_seconds: float | None = None,
        chunk_count: int | None = None,
        latest_job_id: UUID | None = None,
        metadata: dict | None = None,
    ) -> LectureResponse | None: ...

    def delete(self, lecture_id: UUID) -> bool: ...


class InMemoryLectureStore:
    """Zero-dependency in-memory adapter mirroring `core.lectures`."""

    def __init__(self) -> None:
        self._lectures: dict[UUID, LectureResponse] = {}

    def create(
        self,
        *,
        title: str,
        original_filename: str,
        file_extension: str,
        language: str = "vi",
        lecture_id: UUID | None = None,
        latest_job_id: UUID | None = None,
        status: str = "QUEUED",
        metadata: dict | None = None,
    ) -> LectureResponse:
        now = datetime.now(timezone.utc)
        lid = lecture_id or uuid4()
        lecture = LectureResponse(
            id=lid,
            title=title,
            original_filename=original_filename,
            file_extension=file_extension.lstrip("."),
            duration_seconds=None,
            language=language,
            status=status,  # type: ignore[arg-type]
            latest_job_id=latest_job_id,
            chunk_count=0,
            metadata=dict(metadata or {}),
            created_at=now,
            updated_at=now,
        )
        self._lectures[lid] = lecture
        return lecture

    def get(self, lecture_id: UUID) -> LectureResponse | None:
        return self._lectures.get(lecture_id)

    def list(
        self,
        *,
        limit: int = 20,
        offset: int = 0,
        status: str | None = None,
    ) -> tuple[list[LectureResponse], int]:
        items = list(self._lectures.values())
        if status is not None:
            items = [item for item in items if item.status == status]
        items.sort(key=lambda item: item.created_at, reverse=True)
        total = len(items)
        return items[offset : offset + limit], total

    def update_status(
        self,
        lecture_id: UUID,
        status: str,
        *,
        duration_seconds: float | None = None,
        chunk_count: int | None = None,
        latest_job_id: UUID | None = None,
        metadata: dict | None = None,
    ) -> LectureResponse | None:
        existing = self._lectures.get(lecture_id)
        if existing is None:
            return None

        updates: dict[str, Any] = {
            "status": status,
            "updated_at": datetime.now(timezone.utc),
        }
        if duration_seconds is not None:
            updates["duration_seconds"] = float(duration_seconds)
        if chunk_count is not None:
            updates["chunk_count"] = int(chunk_count)
        if latest_job_id is not None:
            updates["latest_job_id"] = latest_job_id
        if metadata is not None:
            merged = dict(existing.metadata)
            merged.update(metadata)
            updates["metadata"] = merged

        updated = existing.model_copy(update=updates)
        self._lectures[lecture_id] = updated
        return updated

    def delete(self, lecture_id: UUID) -> bool:
        return self._lectures.pop(lecture_id, None) is not None


class PostgresLectureStore:
    """PostgreSQL adapter targeting `core.lectures`."""

    _SELECT_COLS = (
        "id, title, original_filename, file_extension, duration_seconds, "
        "language, status, latest_job_id, chunk_count, metadata, created_at, updated_at"
    )

    def __init__(
        self,
        host: str = "localhost",
        port: int = 5432,
        dbname: str = "lecturelens_db",
        user: str = "ll_admin",
        password: str = "ll_secure_password_2026",
        connect_timeout: int = 3,
        connection_factory: Callable[[], Any] | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self.dbname = dbname
        self.user = user
        self.password = password
        self.connect_timeout = connect_timeout
        self._connection_factory = connection_factory

    def _open_connection(self) -> Any:
        if self._connection_factory is not None:
            return self._connection_factory()
        import psycopg2

        return psycopg2.connect(
            host=self.host,
            port=self.port,
            dbname=self.dbname,
            user=self.user,
            password=self.password,
            connect_timeout=self.connect_timeout,
        )

    @contextmanager
    def _transaction(self) -> Iterator[tuple[Any, Any]]:
        conn = self._open_connection()
        cur = conn.cursor()
        try:
            yield conn, cur
            conn.commit()
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass
            raise
        finally:
            try:
                cur.close()
            finally:
                conn.close()

    @staticmethod
    def _row_to_lecture(row: tuple) -> LectureResponse:
        return LectureResponse(
            id=_to_uuid(row[0]),  # type: ignore[arg-type]
            title=str(row[1]),
            original_filename=str(row[2]),
            file_extension=str(row[3]),
            duration_seconds=float(row[4]) if row[4] is not None else None,
            language=str(row[5]),
            status=str(row[6]),  # type: ignore[arg-type]
            latest_job_id=_to_uuid(row[7]),
            chunk_count=int(row[8] or 0),
            metadata=_to_dict(row[9]),
            created_at=row[10],
            updated_at=row[11],
        )

    def create(
        self,
        *,
        title: str,
        original_filename: str,
        file_extension: str,
        language: str = "vi",
        lecture_id: UUID | None = None,
        latest_job_id: UUID | None = None,
        status: str = "QUEUED",
        metadata: dict | None = None,
    ) -> LectureResponse:
        lid = lecture_id or uuid4()
        sql = (
            "INSERT INTO core.lectures "
            "(id, title, original_filename, file_extension, language, status, latest_job_id, metadata) "
            "VALUES (%s::uuid, %s, %s, %s, %s, %s, %s::uuid, %s::jsonb) "
            f"RETURNING {self._SELECT_COLS}"
        )
        with self._transaction() as (_, cur):
            cur.execute(
                sql,
                (
                    str(lid),
                    title,
                    original_filename,
                    file_extension.lstrip("."),
                    language,
                    status,
                    str(latest_job_id) if latest_job_id else None,
                    json.dumps(metadata or {}),
                ),
            )
            row = cur.fetchone()
            return self._row_to_lecture(row)

    def get(self, lecture_id: UUID) -> LectureResponse | None:
        sql = f"SELECT {self._SELECT_COLS} FROM core.lectures WHERE id = %s::uuid"
        with self._transaction() as (_, cur):
            cur.execute(sql, (str(lecture_id),))
            row = cur.fetchone()
        return self._row_to_lecture(row) if row else None

    def list(
        self,
        *,
        limit: int = 20,
        offset: int = 0,
        status: str | None = None,
    ) -> tuple[list[LectureResponse], int]:
        where = "WHERE status = %s " if status is not None else ""
        count_sql = f"SELECT COUNT(*) FROM core.lectures {where}"
        list_sql = (
            f"SELECT {self._SELECT_COLS} FROM core.lectures {where}"
            "ORDER BY created_at DESC LIMIT %s OFFSET %s"
        )
        with self._transaction() as (_, cur):
            if status is not None:
                cur.execute(count_sql, (status,))
            else:
                cur.execute(count_sql)
            total = int(cur.fetchone()[0])

            params = (status, limit, offset) if status is not None else (limit, offset)
            cur.execute(list_sql, params)
            rows = cur.fetchall()

        return [self._row_to_lecture(row) for row in rows], total

    def update_status(
        self,
        lecture_id: UUID,
        status: str,
        *,
        duration_seconds: float | None = None,
        chunk_count: int | None = None,
        latest_job_id: UUID | None = None,
        metadata: dict | None = None,
    ) -> LectureResponse | None:
        clauses = ["status = %s", "updated_at = CURRENT_TIMESTAMP"]
        params: list[Any] = [status]

        if duration_seconds is not None:
            clauses.append("duration_seconds = %s")
            params.append(float(duration_seconds))
        if chunk_count is not None:
            clauses.append("chunk_count = %s")
            params.append(int(chunk_count))
        if latest_job_id is not None:
            clauses.append("latest_job_id = %s::uuid")
            params.append(str(latest_job_id))
        if metadata is not None:
            clauses.append("metadata = COALESCE(metadata, '{}'::jsonb) || %s::jsonb")
            params.append(json.dumps(metadata))

        params.append(str(lecture_id))
        sql = (
            f"UPDATE core.lectures SET {', '.join(clauses)} "
            f"WHERE id = %s::uuid RETURNING {self._SELECT_COLS}"
        )
        with self._transaction() as (_, cur):
            cur.execute(sql, tuple(params))
            row = cur.fetchone()
        return self._row_to_lecture(row) if row else None

    def delete(self, lecture_id: UUID) -> bool:
        with self._transaction() as (_, cur):
            cur.execute("DELETE FROM core.lectures WHERE id = %s::uuid", (str(lecture_id),))
            return bool(cur.rowcount and cur.rowcount > 0)


class CompositeLectureStore:
    """
    Uses PostgresLectureStore when PostgreSQL is reachable and falls back transparently
    to InMemoryLectureStore in offline / unit-test environments.
    """

    def __init__(
        self,
        memory_store: InMemoryLectureStore | None = None,
        postgres_store: PostgresLectureStore | None = None,
        enable_postgres: bool = True,
    ) -> None:
        self.memory_store = memory_store or InMemoryLectureStore()
        self.postgres_store = postgres_store
        self.enable_postgres = enable_postgres

    def _pg_ready(self) -> bool:
        if not self.enable_postgres or self.postgres_store is None:
            return False
        try:
            with self.postgres_store._transaction() as (_, cur):
                cur.execute("SELECT 1")
                row = cur.fetchone()
                return bool(row and row[0] == 1)
        except Exception:
            return False

    def create(
        self,
        *,
        title: str,
        original_filename: str,
        file_extension: str,
        language: str = "vi",
        lecture_id: UUID | None = None,
        latest_job_id: UUID | None = None,
        status: str = "QUEUED",
        metadata: dict | None = None,
    ) -> LectureResponse:
        mem_lecture = self.memory_store.create(
            title=title,
            original_filename=original_filename,
            file_extension=file_extension,
            language=language,
            lecture_id=lecture_id,
            latest_job_id=latest_job_id,
            status=status,
            metadata=metadata,
        )
        if self._pg_ready():
            try:
                assert self.postgres_store is not None
                return self.postgres_store.create(
                    title=title,
                    original_filename=original_filename,
                    file_extension=file_extension,
                    language=language,
                    lecture_id=mem_lecture.id,
                    latest_job_id=latest_job_id,
                    status=status,
                    metadata=metadata,
                )
            except Exception as exc:
                logger.warning("Postgres lecture create failed; kept in memory (%s)", exc)
        return mem_lecture

    def get(self, lecture_id: UUID) -> LectureResponse | None:
        if self._pg_ready():
            try:
                assert self.postgres_store is not None
                pg_lecture = self.postgres_store.get(lecture_id)
                if pg_lecture is not None:
                    return pg_lecture
            except Exception as exc:
                logger.warning("Falling back to InMemoryLectureStore for get: %s", exc)
        return self.memory_store.get(lecture_id)

    def list(
        self,
        *,
        limit: int = 20,
        offset: int = 0,
        status: str | None = None,
    ) -> tuple[list[LectureResponse], int]:
        if self._pg_ready():
            try:
                assert self.postgres_store is not None
                return self.postgres_store.list(limit=limit, offset=offset, status=status)
            except Exception as exc:
                logger.warning("Falling back to InMemoryLectureStore for list: %s", exc)
        return self.memory_store.list(limit=limit, offset=offset, status=status)

    def update_status(
        self,
        lecture_id: UUID,
        status: str,
        *,
        duration_seconds: float | None = None,
        chunk_count: int | None = None,
        latest_job_id: UUID | None = None,
        metadata: dict | None = None,
    ) -> LectureResponse | None:
        mem_updated = self.memory_store.update_status(
            lecture_id,
            status,
            duration_seconds=duration_seconds,
            chunk_count=chunk_count,
            latest_job_id=latest_job_id,
            metadata=metadata,
        )
        if self._pg_ready():
            try:
                assert self.postgres_store is not None
                pg_updated = self.postgres_store.update_status(
                    lecture_id,
                    status,
                    duration_seconds=duration_seconds,
                    chunk_count=chunk_count,
                    latest_job_id=latest_job_id,
                    metadata=metadata,
                )
                if pg_updated is not None:
                    return pg_updated
            except Exception as exc:
                logger.warning("Postgres lecture update_status failed; kept in memory (%s)", exc)
        return mem_updated

    def delete(self, lecture_id: UUID) -> bool:
        mem_deleted = self.memory_store.delete(lecture_id)
        pg_deleted = False
        if self._pg_ready():
            try:
                assert self.postgres_store is not None
                pg_deleted = self.postgres_store.delete(lecture_id)
            except Exception as exc:
                logger.warning("Postgres lecture delete failed (%s)", exc)
        return mem_deleted or pg_deleted
