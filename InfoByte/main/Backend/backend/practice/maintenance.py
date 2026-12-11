"""Finish timed exams and reconcile executions interrupted by a worker restart."""
import asyncio
import logging

from sqlalchemy.exc import SQLAlchemyError

from .quiz import expire_batch
from .service import expire_executions


async def expire_periodically(factory):
    delay = 15
    while True:
        await asyncio.sleep(delay)
        try:
            count = await asyncio.to_thread(expire_batch, factory)
            await asyncio.to_thread(expire_executions, factory)
            delay = 0 if count == 100 else 15
        except SQLAlchemyError as exc:
            logging.getLogger(__name__).warning("Practice maintenance database unavailable (%s)", type(exc).__name__)
            delay = 30
