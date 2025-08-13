import os
import json
import qdrant_client
from llama_index.core import VectorStoreIndex, Settings
from llama_index.core.schema import Document
from llama_index.core.llms import ChatMessage
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from llama_index.vector_stores.qdrant import QdrantVectorStore
from llama_index.core.postprocessor import SentenceTransformerRerank
# [เพิ่ม] import ที่จำเป็นสำหรับสร้าง Filter
from qdrant_client.http import models as rest

from config import settings
from core.llm import llm
from utils.prompts import ROUTING_PROMPT_TEMPLATE, CONDENSE_PROMPT_TEMPLATE
from utils.logging_config import logger

def setup_retrieval_components():
    """Initializes and returns all components required for retrieval and ranking."""
    # logger.info("Setting up retrieval components...")
    
    # 1. Setup LlamaIndex Settings
    embed_model = HuggingFaceEmbedding(model_name=settings.EMBED_MODEL_NAME, device="cuda:0", normalize=True)
    Settings.embed_model = embed_model
    Settings.llm = llm
    
    # Metadata propagation function
    def propagate_metadata_fn(meta): 
        return meta.copy()
    Settings.metadata_fn = propagate_metadata_fn
    
    # 2. Connect to Qdrant Vector Store
    # logger.info(f"Connecting to Qdrant at {settings.QDRANT_URL}")
    client = qdrant_client.QdrantClient(url=settings.QDRANT_URL)
    aclient = qdrant_client.AsyncQdrantClient(url=settings.QDRANT_URL)
    vector_store = QdrantVectorStore(client=client, aclient=aclient, collection_name=settings.QDRANT_COLLECTION)
    rag_index = VectorStoreIndex.from_vector_store(vector_store=vector_store)
    # logger.info(f"Connected to Qdrant collection: '{settings.QDRANT_COLLECTION}'")

    # 3. [เพิ่ม] สร้าง Filter เพื่อเลือกเฉพาะเอกสารที่ status เป็น active
    qdrant_filter = rest.Filter(
        must=[
            rest.FieldCondition(
                key="status",  # ชื่อ field ใน metadata ที่เราต้องการกรอง
                match=rest.MatchValue(value="active") # ค่าที่ต้องการให้ตรงกัน
            )
        ]
    )

    # 4. Initialize Reranker and Retrievers
    # logger.info("Initializing Reranker and Retrievers...")
    reranker = SentenceTransformerRerank(model=settings.RERANKER_MODEL_NAME, top_n=3)
    
    # [แก้ไข] เพิ่ม filter เข้าไปใน retriever
    rag_retriever = rag_index.as_retriever(
        similarity_top_k=10,
        vector_store_kwargs={"filter": qdrant_filter}
    )
 
    return reranker, rag_retriever

# --- Initialize all components on startup ---
reranker, rag_retriever = setup_retrieval_components()


# --- RAG Logic Functions ---
def route_query(query: str, chat_history: list[ChatMessage]) -> str:
    """Decides whether the query should be answered by RAG or a general LLM."""
    conversation_history = '\n'.join([f'{m.role}: {m.content}' for m in chat_history[-4:]]) if chat_history else 'ไม่มี'
    
    prompt = ROUTING_PROMPT_TEMPLATE.format(conversation_history=conversation_history, query=query)
    
    response = llm.complete(prompt)
    decision = response.text.strip().upper().replace("'", "").replace('"', "")

    valid_decisions = ['RAG', 'OUT_OF_SCOPE', 'NEW_TOPIC', 'AMBIGUOUS', 'ABOUT_BOT']
    if decision not in valid_decisions:
        # logger.warning(f"Router returned unexpected value: '{decision}'. Defaulting to 'OUT_OF_SCOPE'.")
        return 'OUT_OF_SCOPE'

    # logger.info(f"Routing decision: '{decision}' for query: '{query}'")
    return decision


async def condense_query(last_query_context: str, chat_history: str, current_question: str) -> str:
    """Condenses chat history and the current question into a single, standalone query."""
    if not last_query_context and not chat_history:
        return current_question
        
    prompt = CONDENSE_PROMPT_TEMPLATE.format(
        last_query_context=last_query_context or "ยังไม่มี",
        chat_history=chat_history or "ยังไม่มี",
        question=current_question
    )
    
    # logger.info("Condensing query with LLM...")
    response = await llm.acomplete(prompt)
    condensed_question = response.text.replace("คำค้นหาใหม่ที่สมบูรณ์:", "").strip()
    
    if not condensed_question: 
        condensed_question = current_question
        
    # logger.info(f"--- Original Question: {current_question} --- Condensed Question: {condensed_question} ---")
    return condensed_question