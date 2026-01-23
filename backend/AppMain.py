from dotenv import load_dotenv
load_dotenv()

import logging
import uvicorn
from fastapi import FastAPI
from controller.ChatController import router

def createApp() -> FastAPI:
    logging.basicConfig(level=logging.INFO)
    app = FastAPI(title="BriqueBot")
    app.include_router(router, prefix="/api")
    return app

app = createApp()

if __name__ == "__main__":
    # 실행버튼(IDE)로 바로 실행
    uvicorn.run(
        "AppMain:app",
        host="0.0.0.0",
        port=8080,
        reload=True
    )