from dotenv import load_dotenv
load_dotenv()

import logging
from fastapi import FastAPI
from controller.ChatController import router

def createApp() -> FastAPI:
    logging.basicConfig(level=logging.INFO)
    app = FastAPI(title="BriqueBot")
    app.include_router(router, prefix="/api")
    return app

app = createApp()
