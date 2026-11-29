"""
JobStore Deep Module: Persistent ingest job tracking (`core.ingest_jobs`)
and crash recovery across InMemory, PostgreSQL, and Composite adapters.
Replaces SpringJobReporter for standalone Core Backend operation.
"""
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
import logging
from typing import Any, Protocol, runtime_checkable
from uuid import UUID, uuid4

from lecturelens.api.schemas import JobResponse
from lecturelens.stores.chunk_store import _to_uuid

logger = logging.getLogger("lecturelens.job_store")

INTERRUPTED_STATUSES = ("QUEUED", "PROCESSING_STT", "CHUNKING", "EMBEDDING")
ACTIVE_STARTED_STATUSES = ("PROCESSING_STT", "CHUNKING", "EMBEDDING")
TERMINAL_STATUSES = ("READY", "FAILED")


@runtime_checkable
class JobStoreProtocol(Protocol):
    """Seam for ingest job persistence, progress reporting, and crash recovery."""

    def create(
        self,
        lecture_id: UUID,
        *,
        job_id: UUID | None = None,
        status: str = "QUEUED",
    ) -> JobResponse: ...

    def get(self, job_id: UUID) -> JobResponse | None: ...

    def list_by_lecture(self, lecture_id: UUID) -> list[JobResponse]: ...

    async def report(
        self,
        job_id: UUID,
        status: str,
        progress: int,
        error_message: str | None = None,
    ) -> bool: ...

    def mark_interrupted_jobs_failed(
        self,
        reason: str = "Interrupted by server restart",
    ) -> int: ...


class InMemoryJobStore:
    """Zero-dependency in-memory adapter mirroring `core.ingest_jobs`."""

    def __init__(self) -> None:
        self._jobs: dict[UUID, JobResponse] = {}
        self.records: list[dict[str, Any]] = []

    def create(
        self,
        lecture_id: UUID,
        *,
        job_id: UUID | None = None,
        status: str = "QUEUED",
    ) -> JobResponse:
        now = datetime.now(timezone.utc)
        jid = job_id or uuid4()
        job = JobResponse(
            id=jid,
            lecture_id=lecture_id,
            status=status,  # type: ignore[arg-type]
            progress_percentage=0,
            error_message=None,
            started_at=None,
            completed_at=None,
            created_at=now,
            updated_at=now,
        )
        self._jobs[jid] = job
        return job

    def get(self, job_id: UUID) -> JobResponse | None:
        return self._jobs.get(job_id)

    def list_by_lecture(self, lecture_id: UUID) -> list[JobResponse]:
        items = [job for job in self._jobs.values() if job.lecture_id == lecture_id]
        items.sort(key=lambda item: item.created_at, reverse=True)
        return items

    async def report(
        self,
        job_id: UUID,
        status: str,
        progress: int,
        error_message: str | None = None,
    ) -> bool:
        clamped_progress = max(0, min(100, int(progress)))
        self.records.append(
            {
                "job_id": job_id,
                "status": status,
                "progress": clamped_progress,
                "error_message": error_message,
            }
        )
        existing = self._jobs.get(job_id)
        if existing is None:
            return True

        now = datetime.now(timezone.utc)
        started_at = existing.started_at
        if started_at is None and status in ACTIVE_STARTED_STATUSES:
            started_at = now

        completed_at = existing.completed_at
        if status in TERMINAL_STATUSES:
            completed_at = now

        self._jobs[job_id] = existing.model_copy(
            update={
                "status": status,
                "progress_percentage": clamped_progress,
                "error_message": error_message,
                "started_at": started_at,
                "completed_at": completed_at,
                "updated_at": now,
            }
        )
        return True

    def mark_interrupted_jobs_failed(
        self,
        reason: str = "Interrupted by server restart",
    ) -> int:
        now = datetime.now(timezone.utc)
        count = 0
        for jid, job in list(self._jobs.items()):
            if job.status in INTERRUPTED_STATUSES:
                self._jobs[jid] = job.model_copy(
                    update={
                        "status": "FAILED",
                        "error_message": reason,
                        "completed_at": now,
                        "updated_at": now,
                    }
                )
                count += 1
        return count


class PostgresJobStore:
    """PostgreSQL adapter targeting `core.ingest_jobs`."""

    _SELECT_COLS = (
        "id, lecture_id, status, progress_percentage, error_message, "
        "started_at, completed_at, created_at, updated_at"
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
    def _row_to_job(row: tuple) -> JobResponse:
        return JobResponse(
            id=_to_uuid(row[0]),  # type: ignore[arg-type]
            lecture_id=_to_uuid(row[1]),  # type: ignore[arg-type]
            status=str(row[2]),  # type: ignore[arg-type]
            progress_percentage=int(row[3] or 0),
            error_message=str(row[4]) if row[4] is not None else None,
            started_at=row[5],
            completed_at=row[6],
            created_at=row[7],
            updated_at=row[8],
        )

    def create(
        self,
        lecture_id: UUID,
        *,
        job_id: UUID | None = None,
        status: str = "QUEUED",
    ) -> JobResponse:
        jid = job_id or uuid4()
        sql = (
            "INSERT INTO core.ingest_jobs (id, lecture_id, status) "
            "VALUES (%s::uuid, %s::uuid, %s) "
            f"RETURNING {self._SELECT_COLS}"
        )
        with self._transaction() as (_, cur):
            cur.execute(sql, (str(jid), str(lecture_id), status))
            row = cur.fetchone()
            return self._row_to_job(row)

    def get(self, job_id: UUID) -> JobResponse | None:
        sql = f"SELECT {self._SELECT_COLS} FROM core.ingest_jobs WHERE id = %s::uuid"
        with self._transaction() as (_, cur):
            cur.execute(sql, (str(job_id),))
            row = cur.fetchone()
        return self._row_to_job(row) if row else None

    def list_by_lecture(self, lecture_id: UUID) -> list[JobResponse]:
        sql = (
            f"SELECT {self._SELECT_COLS} FROM core.ingest_jobs "
            "WHERE lecture_id = %s::uuid ORDER BY created_at DESC"
        )
        with self._transaction() as (_, cur):
            cur.execute(sql, (str(lecture_id),))
            rows = cur.fetchall()
        return [self._row_to_job(row) for row in rows]

    async def report(
        self,
        job_id: UUID,
        status: str,
        progress: int,
        error_message: str | None = None,
    ) -> bool:
        clamped_progress = max(0, min(100, int(progress)))
        set_started = (
            "COALESCE(started_at, CURRENT_TIMESTAMP)"
            if status in ACTIVE_STARTED_STATUSES
            else "started_at"
        )
        set_completed = (
            "CURRENT_TIMESTAMP" if status in TERMINAL_STATUSES else "completed_at"
        )
        sql = (
            "UPDATE core.ingest_jobs "
            f"SET status = %s, progress_percentage = %s, error_message = %s, "
            f"started_at = {set_started}, completed_at = {set_completed}, "
            "updated_at = CURRENT_TIMESTAMP "
            "WHERE id = %s::uuid"
        )
        try:
            with self._transaction() as (_, cur):
                cur.execute(sql, (status, clamped_progress, error_message, str(job_id)))
                return bool(cur.rowcount and cur.rowcount > 0)
        except Exception as exc:
            logger.warning("Postgres job report failed for %s (%s)", job_id, exc)
            return False

    def mark_interrupted_jobs_failed(
        self,
        reason: str = "Interrupted by server restart",
    ) -> int:
        update_jobs_sql = (
            "UPDATE core.ingest_jobs "
            "SET status = 'FAILED', error_message = %s, "
            "completed_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP "
            "WHERE status = ANY(%s) "
            "RETURNING id"
        )
        update_lectures_sql = (
            "UPDATE core.lectures "
            "SET status = 'FAILED', updated_at = CURRENT_TIMESTAMP "
            "WHERE latest_job_id = ANY(%s::uuid[])"
        )
        with self._transaction() as (_, cur):
            cur.execute(update_jobs_sql, (reason, list(INTERRUPTED_STATUSES)))
            rows = cur.fetchall()
            job_ids = [str(row[0]) for row in rows]
            if job_ids:
                cur.execute(update_lectures_sql, (job_ids,))
            return len(job_ids)


class CompositeJobStore:
    """
    Uses PostgresJobStore when PostgreSQL is reachable and falls back transparently
    to InMemoryJobStore in offline / unit-test environments.
    """

    def __init__(
        self,
        memory_store: InMemoryJobStore | None = None,
        postgres_store: PostgresJobStore | None = None,
        enable_postgres: bool = True,
    ) -> None:
        self.memory_store = memory_store or InMemoryJobStore()
        self.postgres_store = postgres_store
        self.enable_postgres = enable_postgres

    @property
    def records(self) -> list[dict[str, Any]]:
        return self.memory_store.records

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
        lecture_id: UUID,
        *,
        job_id: UUID | None = None,
        status: str = "QUEUED",
    ) -> JobResponse:
        mem_job = self.memory_store.create(lecture_id, job_id=job_id, status=status)
        if self._pg_ready():
            try:
                assert self.postgres_store is not None
                return self.postgres_store.create(
                    lecture_id,
                    job_id=mem_job.id,
                    status=status,
                )
            except Exception as exc:
                logger.warning("Postgres job create failed; kept in memory (%s)", exc)
        return mem_job

    def get(self, job_id: UUID) -> JobResponse | None:
        if self._pg_ready():
            try:
                assert self.postgres_store is not None
                pg_job = self.postgres_store.get(job_id)
                if pg_job is not None:
                    return pg_job
            except Exception as exc:
                logger.warning("Falling back to InMemoryJobStore for get: %s", exc)
        return self.memory_store.get(job_id)

    def list_by_lecture(self, lecture_id: UUID) -> list[JobResponse]:
        if self._pg_ready():
            try:
                assert self.postgres_store is not None
                return self.postgres_store.list_by_lecture(lecture_id)
            except Exception as exc:
                logger.warning("Falling back to InMemoryJobStore for list_by_lecture: %s", exc)
        return self.memory_store.list_by_lecture(lecture_id)

    async def report(
        self,
        job_id: UUID,
        status: str,
        progress: int,
        error_message: str | None = None,
    ) -> bool:
        mem_ok = await self.memory_store.report(
            job_id=job_id,
            status=status,
            progress=progress,
            error_message=error_message,
        )
        if self._pg_ready():
            try:
                assert self.postgres_store is not None
                pg_ok = await self.postgres_store.report(
                    job_id=job_id,
                    status=status,
                    progress=progress,
                    error_message=error_message,
                )
                return pg_ok or mem_ok
            except Exception as exc:
                logger.warning("Postgres job report failed; kept in memory (%s)", exc)
        return mem_ok

    def mark_interrupted_jobs_failed(
        self,
        reason: str = "Interrupted by server restart",
    ) -> int:
        mem_count = self.memory_store.mark_interrupted_jobs_failed(reason=reason)
        pg_count = 0
        if self._pg_ready():
            try:
                assert self.postgres_store is not None
                pg_count = self.postgres_store.mark_interrupted_jobs_failed(reason=reason)
            except Exception as exc:
                logger.warning("Postgres crash recovery failed (%s)", exc)
        return max(mem_count, pg_count)
