from fastapi import FastAPI
import uvicorn

# Import routers from the api directory
from api import chat, search # Modified this line

# Initialize the main FastAPI app
app = FastAPI(
    title="น้องไอดิน (AI-din) RAG API",
    description="API for Department of Lands (DOL) RAG Chatbot with Hybrid Search",
    version="2.0.0"
)

# Include the routers into the main app
# All endpoints from api/chat.py will be added
app.include_router(chat.router)
# All endpoints from api/search.py will be added
app.include_router(search.router) # Modified this line

@app.get("/", tags=["Root"])
def read_root():
    return {"message": "Welcome to the AI-din RAG API. Visit /docs for documentation."}


if __name__ == "__main__":
    # Note: When running with uvicorn from the command line, use "main:app"
    # The command `uvicorn main:app --reload --host 0.0.0.0 --port 8700`
    uvicorn.run(app, host="0.0.0.0", port=8700)