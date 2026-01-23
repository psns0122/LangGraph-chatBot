from __future__ import annotations

from dotenv import load_dotenv
load_dotenv()

import os
import logging
import uvicorn
import pytz
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from controller.ChatController import router
from infrastructure.catalog.DocCardStore import DocCardStore
from infrastructure.rag.RagClient import RagClient

logger = logging.getLogger("AppMain")


def createApp() -> FastAPI:
    logging.basicConfig(level=logging.INFO)

    # 인덱스/스토어는 앱 생명주기 동안 1회만 생성
    cardStore = DocCardStore()
    ragClient = RagClient()

    # 스케줄러(한국 시간)
    scheduler = BackgroundScheduler(timezone=pytz.timezone("Asia/Seoul"))

    def internalHourlyRebuild():
        """
        매시간 정각:
        - 카드 인덱스 swap rebuild
        - 본문 RAG 인덱스 swap rebuild
        - 오래된 버전 cleanup
        """
        logger.info("[scheduler] rebuild start")
        try:
            cardStore.rebuildIndexSwap()
            ragClient.rebuildIndexSwap()
            cardStore.cleanupOld(keepLatest=2, maxAgeDays=2)
            ragClient.cleanupOld(keepLatest=2, maxAgeDays=2)
            logger.info("[scheduler] rebuild done")
        except Exception as e:
            logger.exception(f"[scheduler] rebuild failed: {e}")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # uvicorn reload=True 환경에서는 프로세스가 2개(리로더/서버)로 떠서
        # 스케줄러가 중복 실행될 수 있음.
        # 개발 중에는 기본 OFF, 필요하면 ENABLE_SCHEDULER=1로 켜기.
        enableScheduler = os.environ.get("ENABLE_SCHEDULER", "0") == "1"

        if enableScheduler:
            scheduler.add_job(
                internalHourlyRebuild,
                trigger=CronTrigger(minute=0),  # 매 1시간 단위(정각)
                id="hourly_rebuild",
                replace_existing=True,
                max_instances=1,
                coalesce=True,
            )
            scheduler.start()
            logger.info("[scheduler] started (hourly at :00)")
        else:
            logger.info("[scheduler] disabled (set ENABLE_SCHEDULER=1 to enable)")

        try:
            yield
        finally:
            if enableScheduler:
                scheduler.shutdown(wait=False)
                logger.info("[scheduler] shutdown")

    app = FastAPI(title="BriqueBot", lifespan=lifespan)
    app.include_router(router, prefix="/api")
    return app


app = createApp()


if __name__ == "__main__":
    baseDir = Path(__file__).resolve().parent
    uvicorn.run(
        "AppMain:app",
        host="0.0.0.0",
        port=8080,
        reload=False,
        # reload=True,
        # reload_dirs=[
        #     str(baseDir / "controller"),
        #     str(baseDir / "application"),
        #     str(baseDir / "infrastructure"),
        #     str(baseDir / "domain"),
        # ],
    )
