from fastapi import APIRouter
from pydantic import BaseModel
from typing import Dict, Any
from fastapi.responses import JSONResponse
import asyncio
import time

# --- Local Imports ---
from utils.logging_config import my_log, logger
from utils.prompts import DOL_RAG_PROMPT
from utils.helpers import format_reference
from core.retrieval import (
    reranker,
    rag_retriever,
    route_query,
)
from llama_index.core.schema import QueryBundle

# สร้าง APIRouter instance
router = APIRouter(
    tags=["Search"],   # (Optional) จัดกลุ่มในหน้า Swagger UI
)

class SearchRequest(BaseModel):
    session_id: str
    query: str

@router.post("/search", response_class=JSONResponse)
async def diagnostic_search(r: SearchRequest) -> Dict[str, Any]:
    #
    # ===> นำโค้ดทั้งหมดของฟังก์ชัน diagnostic_search เดิมมาวางที่นี่ <===
    #
    start_time = time.time()
    session_id, user_query = r.session_id, r.query
    final_response = {}
    status = "completed"
    
    try:
        decision = await asyncio.to_thread(route_query, r.query, []) 
<<<<<<< HEAD
        # logger.info(f"Search endpoint routing decision for '{user_query}': {decision}", extra={"session_id": session_id, "type": "search_diagnostic"})
=======
        logger.info(f"Search endpoint routing decision for '{user_query}': {decision}", extra={"session_id": session_id, "type": "search_diagnostic"})
>>>>>>> origin/main

        # Retrieve from both sources
        rag_nodes = await rag_retriever.aretrieve(r.query)

        # Add source metadata for debugging
        for n in rag_nodes: n.node.metadata["source"] = "QDRANT"

        all_nodes = rag_nodes 

        # Format pre-reranked results
        retrieval_results_topk = [{"score": float(n.score), "metadata": n.node.metadata, "text_preview": n.node.get_content()} for n in all_nodes]

        # Rerank using SentenceTransformerRerank
        query_bundle = QueryBundle(query_str=r.query)
        reranked_nodes = reranker.postprocess_nodes(all_nodes, query_bundle=query_bundle)

        retrieval_results_reranked = [{"score": float(n.score), "metadata": n.metadata, "text_preview": n.text} for n in reranked_nodes]

        context_for_llm = "\n\n---\n\n".join([n["text_preview"] for n in retrieval_results_reranked])
        full_prompt_for_llm = f"{DOL_RAG_PROMPT}\n\n### Context from Knowledge Base:\n{context_for_llm}\n\n### User's Query:\n{r.query}\n\n### Your Answer:\n"

        full_response_text = {
            "query": r.query,
            "queryAnalysis": {"routingDecision": decision},
            "retrievalTopKResults": {"count": len(retrieval_results_topk), "nodes": retrieval_results_topk},
            "retrievalRerankedTopN": {"count": len(retrieval_results_reranked), "nodes": retrieval_results_reranked},
            "contextThatWouldBeSentToLLM": context_for_llm,
            "fullPromptForLLM": full_prompt_for_llm,
            "reference_path": list({format_reference(n['metadata']) for n in retrieval_results_reranked})
        }
        final_response.update(full_response_text)

    except Exception as e:
        status = "error"
<<<<<<< HEAD
        # logger.error("Exception in /search endpoint", exc_info=True, extra={"session_id": session_id, "type": "search_error"})
=======
        logger.error("Exception in /search endpoint", exc_info=True, extra={"session_id": session_id, "type": "search_error"})
>>>>>>> origin/main
        final_response["error"] = f"An error occurred: {e}"

    finally:
        elapsed = time.time() - start_time
        final_response["time_seconds"] = f"{elapsed:.3f}s"
        log_data = {"elapsed_time": f"{elapsed:.3f}s", "status": status, "query": user_query}
        my_log(session_id, log_data, type_="search")

    return JSONResponse(content=final_response)