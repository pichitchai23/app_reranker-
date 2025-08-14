import os
import json
import qdrant_client
from llama_index.core import VectorStoreIndex, Settings, Document # [เพิ่ม] Document
from llama_index.core.schema import Document # [เพิ่ม] Document (อาจจะซ้ำ เอาไว้ตัวเดียว)
from llama_index.core.llms import ChatMessage
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from llama_index.vector_stores.qdrant import QdrantVectorStore
from llama_index.core.postprocessor import SentenceTransformerRerank
from qdrant_client.http import models as rest

# ---> [เพิ่ม] Imports สำหรับ Hybrid Search <---
from llama_index.core.retrievers import QueryFusionRetriever
from llama_index.retrievers.bm25 import BM25Retriever

from config import settings
from core.llm import llm
from utils.prompts import ROUTING_PROMPT_TEMPLATE, CONDENSE_PROMPT_TEMPLATE
from utils.logging_config import logger

# ---> [เพิ่ม] ฟังก์ชันโหลด BM25 nodes จากไฟล์ JSON <---
def load_nodes_from_json(path):
    logger.info(f"Attempting to load BM25 nodes from {path}...")
    with open(path, 'r', encoding='utf-8') as f:
        serializable_nodes = json.load(f)
    nodes = [Document.from_dict(node_dict) for node_dict in serializable_nodes]
    logger.info(f"BM25 nodes loaded successfully from {path}")
    return nodes

def setup_retrieval_components():
    """Initializes and returns all components required for retrieval and ranking."""
    embed_model = HuggingFaceEmbedding(model_name=settings.EMBED_MODEL_NAME, device="cuda:0", normalize=True)
    Settings.embed_model = embed_model
    Settings.llm = llm
    
    def propagate_metadata_fn(meta): 
        return meta.copy()
    Settings.metadata_fn = propagate_metadata_fn
    
    client = qdrant_client.QdrantClient(url=settings.QDRANT_URL)
    aclient = qdrant_client.AsyncQdrantClient(url=settings.QDRANT_URL)
    vector_store = QdrantVectorStore(client=client, aclient=aclient, collection_name=settings.QDRANT_COLLECTION)
    rag_index = VectorStoreIndex.from_vector_store(vector_store=vector_store)

    qdrant_filter = rest.Filter(
        must=[
            rest.FieldCondition(key="status", match=rest.MatchValue(value="active"))
        ]
    )

    reranker = SentenceTransformerRerank(model=settings.RERANKER_MODEL_NAME, top_n=3)
    
    # [แก้ไข] Vector retriever ตัวเดิม
    rag_retriever = rag_index.as_retriever(
        similarity_top_k=5, # <--- [ปรับจูน] ลด k ลงเหลือ 5-6 เพื่อประสิทธิภาพ
        vector_store_kwargs={"filter": qdrant_filter}
    )

    # ---> [เพิ่ม] สร้าง BM25 Retriever <---
    # ต้องแน่ใจว่า Path นี้ถูกต้อง และมีไฟล์ nodes_qa.json อยู่จริง
    nodes_qa = load_nodes_from_json(settings.BM25_NODES_PATH)
    bm25_retriever = BM25Retriever.from_defaults(
        nodes=nodes_qa, 
        similarity_top_k=5
    )

    # ---> [เพิ่ม] สร้าง Fusion Retriever (หัวใจของ Hybrid Search) <---
    fusion_retriever = QueryFusionRetriever(
        retrievers=[rag_retriever, bm25_retriever],
        mode="reciprocal_rerank", # ใช้วิธีรวมผลลัพธ์แบบ RRF ที่ดีที่สุด
        use_async=True,
        llm=llm,
    )
 
    # [แก้ไข] คืนค่า retriever ตัวใหม่ที่เราสร้างขึ้น
    return reranker, fusion_retriever


# [แก้ไข] เปลี่ยนชื่อตัวแปรให้สื่อความหมายมากขึ้น
reranker, fusion_retriever = setup_retrieval_components()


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