import logging
from fastapi import FastAPI
from backend.controller.ChatController import router

def createApp() -> FastAPI:
    logging.basicConfig(level=logging.INFO)
    app = FastAPI(title="BriqueBot")
    app.include_router(router, prefix="/api")
    return app

app = createApp()
