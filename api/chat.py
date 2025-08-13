from fastapi import APIRouter
from pydantic import BaseModel
<<<<<<< HEAD
from typing import Dict, Any, AsyncGenerator, List
=======
from typing import Dict, Any, AsyncGenerator
>>>>>>> origin/main
from fastapi.responses import JSONResponse, StreamingResponse
import uuid
import time
import json
import asyncio

# --- Local Imports ---
from config import settings
from utils.logging_config import my_log
from utils.prompts import *
<<<<<<< HEAD
from utils.helpers import format_reference
from core.llm import llm
from core.memory import user_memory_manager
from core.retrieval import rag_retriever, reranker, route_query, condense_query
from llama_index.core.chat_engine import CondensePlusContextChatEngine
from llama_index.core.llms import ChatMessage
from llama_index.core.schema import QueryBundle, NodeWithScore
=======
from utils.helpers import format_reference, check_semantic_ambiguity
from core.llm import llm
from core.memory import user_memory_manager
# +++ แก้ไข: เพิ่ม reranker ใน import +++
from core.retrieval import rag_retriever, reranker, route_query, condense_query
from llama_index.core.chat_engine import CondensePlusContextChatEngine
from llama_index.core.llms import ChatMessage
from llama_index.core.schema import QueryBundle
>>>>>>> origin/main


router = APIRouter(
    tags=["Chat"], # จัดกลุ่มในหน้า Swagger UI
)

class ChatRequest(BaseModel):
    session_id: str
    query: str

<<<<<<< HEAD
# --- START: ✅ ปรับปรุงฟังก์ชันตรวจสอบความกำกวม (Hybrid Logic) ---
def check_semantic_ambiguity(nodes: List[NodeWithScore], threshold: int = 3) -> list[str] | None:
    """
    ตรวจสอบความกำกวมจากความหลากหลายของหัวข้อ (Title) ของเอกสาร
    จะถือว่ากำกวมเมื่อมีหัวข้อที่ไม่ซ้ำกันตั้งแต่ `threshold` จำนวนขึ้นไป
    """
    if not nodes or len(nodes) < threshold:
        return None

    unique_titles = sorted(list({
        n.node.metadata.get("node_title") 
        for n in nodes if n.node.metadata.get("node_title")
    }))
    
    if len(unique_titles) >= threshold:
        return unique_titles
            
    return None
# --- END: ✅ ปรับปรุงฟังก์ชัน ---


=======
>>>>>>> origin/main
@router.post("/chat", response_class=JSONResponse)
async def chat_with_routing(r: ChatRequest) -> Dict[str, Any]:
    start_time = time.time()
    session_id = r.session_id if r.session_id else str(uuid.uuid4())
    user_query = r.query.strip()
    decision, full_response_text, response_source, status = "N/A", "", "N/A", "completed"
    reference_path, retrieved_nodes_preview = [], []

    try:
        memory_data = await user_memory_manager.get_memory_data(session_id)
        buffer = memory_data["buffer"]
        last_successful_query = memory_data.get("last_successful_query")
        
        current_chat_history_msgs = buffer.get()
        initial_decision = await asyncio.to_thread(route_query, user_query, current_chat_history_msgs)

        if initial_decision == 'NEW_TOPIC':
            await user_memory_manager.reset_memory(session_id)
            buffer = await user_memory_manager.get_buffer(session_id)
            last_successful_query, current_chat_history_msgs = None, []
            decision = await asyncio.to_thread(route_query, user_query, [])
        else:
            decision = initial_decision

        if decision == "RAG":
            query_for_retrieval = user_query
            current_chat_history_str = "\n".join([f"{msg.role}: {msg.content}" for msg in current_chat_history_msgs])
            if current_chat_history_str:
                query_for_retrieval = await condense_query(last_successful_query, current_chat_history_str, user_query)
            
<<<<<<< HEAD
            retrieved_nodes = await rag_retriever.aretrieve(query_for_retrieval)
            reranked_nodes = await asyncio.to_thread(
                reranker.postprocess_nodes, retrieved_nodes, query_bundle=QueryBundle(query_for_retrieval)
            )
            final_filtered_nodes = [n for n in reranked_nodes if n.score >= settings.RERANKER_SCORE_THRESHOLD]
=======
            # +++ START: แก้ไข Logic เป็น Retrieve -> Rerank -> Filter +++
            # 1. Retrieve
            retrieved_nodes = await rag_retriever.aretrieve(query_for_retrieval)
            # 2. Rerank
            reranked_nodes = await asyncio.to_thread(
                reranker.postprocess_nodes, retrieved_nodes, query_bundle=QueryBundle(query_for_retrieval)
            )
            # 3. Filter
            final_filtered_nodes = [n for n in reranked_nodes if n.score >= settings.RERANKER_SCORE_THRESHOLD]
            # +++ END: แก้ไข Logic +++
>>>>>>> origin/main
            
            if not final_filtered_nodes:
                response_source, decision = "NoContext", "RAG_NO_CONTEXT_SCORE"
                full_response_text = OUT_OF_SCOPE
            else:
                ambiguous_titles = None
<<<<<<< HEAD
                is_first_turn = not current_chat_history_msgs

                # --- START: ✅ ใช้ Logic การตัดสินใจแบบ Hybrid ---
                if is_first_turn:
                    # ด่านที่ 1: ตรวจสอบ "Direct Hit" (แก้ปัญหากำกวมผิด)
                    if final_filtered_nodes[0].score > 0.98:
                        ambiguous_titles = None 
                    else:
                        # ด่านที่ 2: ถ้าไม่ใช่ Direct Hit ให้ตรวจความหลากหลายของ Title (แก้ปัญหาไม่เจอกำกวม)
                        ambiguous_titles = check_semantic_ambiguity(final_filtered_nodes)
                # --- END: ✅ Logic การตัดสินใจ ---
=======
                if not current_chat_history_msgs:
                    ambiguous_titles = check_semantic_ambiguity(final_filtered_nodes, threshold=3)
>>>>>>> origin/main

                if ambiguous_titles:
                    response_source = "SemanticAmbiguityClarification"
                    response_parts = [ f"สวัสดีครับ คำถามของคุณ \"{user_query}\" อาจหมายถึงหลายหัวข้อครับ", "เพื่อให้ได้คำตอบที่แม่นยำที่สุด ไม่ทราบว่าคุณหมายถึงเรื่องใดโดยเฉพาะครับ:" ]
                    response_parts.extend([f"• {title}" for title in ambiguous_titles])
                    full_response_text = "\n".join(response_parts)
                    buffer.put(ChatMessage(role="user", content=user_query))
                    buffer.put(ChatMessage(role="assistant", content=full_response_text))
                else:
                    retrieved_nodes_preview = [{"score": float(n.score), "metadata": n.metadata, "text_preview": n.text} for n in final_filtered_nodes]
                    
<<<<<<< HEAD
=======
                    is_first_turn = not current_chat_history_msgs
>>>>>>> origin/main
                    if is_first_turn:
                        context_str = "\n\n---\n\n".join([node.get_content() for node in final_filtered_nodes])
                        prompt_to_use = FIRST_RAG_PROMPT_TEMPLATE.format(context_str=context_str, question=query_for_retrieval)
                        response = await llm.acomplete(prompt_to_use)
                        full_response_text = response.text
                        response_source = "QA"
                        buffer.put(ChatMessage(role="user", content=user_query))
                        buffer.put(ChatMessage(role="assistant", content=full_response_text.strip()))
                    else:
<<<<<<< HEAD
=======
                        # +++ แก้ไข: เพิ่ม node_postprocessors=[reranker] +++
>>>>>>> origin/main
                        chat_engine = CondensePlusContextChatEngine.from_defaults(
                            retriever=rag_retriever, 
                            llm=llm, 
                            memory=buffer, 
                            context_prompt=CONDENSE_PLUS_CONTEXT_PROMPT_TEMPLATE,
                            node_postprocessors=[reranker]
                        )
                        response = await chat_engine.achat(query_for_retrieval)
                        full_response_text = response.response
                        response_source = "QA"

                    if final_filtered_nodes:
<<<<<<< HEAD
                        reference_path = list({format_reference(n.metadata) for n in final_filtered_nodes})
=======
                        reference_path = list({format_reference(node.metadata) for node in final_filtered_nodes})
>>>>>>> origin/main
                        await user_memory_manager.set_last_successful_query(session_id, query_for_retrieval)
        
        elif decision == 'ABOUT_BOT':
            full_response_text, response_source = ABOUT_BOT, "About_Bot"
        elif decision == 'AMBIGUOUS':
             full_response_text, response_source = "สวัสดีครับ เพื่อให้ได้คำตอบที่ถูกต้อง รบกวนช่วยระบุเพิ่มเติมได้ไหมครับว่าคำถามของคุณเกี่ยวกับเรื่องใดครับ?", "Ambiguous"
        elif decision == 'OUT_OF_SCOPE':
            full_response_text, response_source = OUT_OF_SCOPE, "OutOfScope"
        else:
            status = "error"
            full_response_text = f"Error: Invalid decision '{decision}'"

    except Exception as e:
        status, full_response_text = "error", f"An unexpected error occurred: {e}"
        print(f"ERROR in /chat: {e}")

    if reference_path:
        full_response_text += "\n\nอ้างอิงจาก:\n" + "\n".join([f"- {ref}" for ref in reference_path])

    elapsed = time.time() - start_time
<<<<<<< HEAD
    log_entry = { "query": user_query, "decision": decision, "response": full_response_text, "source": response_source, "reference": reference_path, "status": status, "elapsed_time": f"{elapsed:.3f}s", "retrieved_nodes_preview": retrieved_nodes_preview }
=======
    log_entry = { "query": user_query, "decision": decision, "response": full_response_text, "source": response_source, "reference": reference_path, "status": status, "time_seconds": f"{elapsed:.3f}s", "retrieved_nodes_preview": retrieved_nodes_preview }
>>>>>>> origin/main
    my_log(session_id, log_entry, type_="chat")
    
    return JSONResponse(content=log_entry)


@router.post("/chat/stream", response_class=StreamingResponse)
async def stream_chat_with_routing(r: ChatRequest) -> StreamingResponse:
    async def generate_stream_response() -> AsyncGenerator[str, None]:
        start_time = time.time()
        session_id = r.session_id if r.session_id else str(uuid.uuid4())
        user_query = r.query.strip()
        decision, full_response_text, response_source, status = "N/A", "", "N/A", "completed"
        reference_path, retrieved_nodes_preview = [], []

        try:
            memory_data = await user_memory_manager.get_memory_data(session_id)
            buffer = memory_data["buffer"]
            last_successful_query = memory_data.get("last_successful_query")
            
            current_chat_history_msgs = buffer.get()
            initial_decision = await asyncio.to_thread(route_query, user_query, current_chat_history_msgs)
            yield f"data: {json.dumps({'type': 'routing_initial_decision', 'decision': initial_decision}, ensure_ascii=False)}\n\n"

            if initial_decision == 'NEW_TOPIC':
                await user_memory_manager.reset_memory(session_id)
                buffer = await user_memory_manager.get_buffer(session_id)
                last_successful_query, current_chat_history_msgs = None, []
                yield f"data: {json.dumps({'type': 'system_message', 'content': 'ตรวจพบการเปลี่ยนหัวข้อ...'}, ensure_ascii=False)}\n\n"
                decision = await asyncio.to_thread(route_query, user_query, [])
            else:
                decision = initial_decision

            yield f"data: {json.dumps({'type': 'routing_final_decision', 'decision': decision}, ensure_ascii=False)}\n\n"

            if decision == "RAG":
                query_for_retrieval = user_query
                current_chat_history_str = "\n".join([f"{msg.role}: {msg.content}" for msg in current_chat_history_msgs])

                if current_chat_history_str:
                    yield f"data: {json.dumps({'type': 'system_message', 'content': 'กำลังสรุปคำถามจากบริบท...'}, ensure_ascii=False)}\n\n"
                    query_for_retrieval = await condense_query(last_successful_query, current_chat_history_str, user_query)
                
<<<<<<< HEAD
                retrieved_nodes = await rag_retriever.aretrieve(query_for_retrieval)
                reranked_nodes = await asyncio.to_thread(
                    reranker.postprocess_nodes, retrieved_nodes, query_bundle=QueryBundle(query_for_retrieval)
                )
                final_filtered_nodes = [n for n in reranked_nodes if n.score >= settings.RERANKER_SCORE_THRESHOLD]
=======
                # +++ START: แก้ไข Logic เป็น Retrieve -> Rerank -> Filter +++
                # 1. Retrieve
                retrieved_nodes = await rag_retriever.aretrieve(query_for_retrieval)
                # 2. Rerank
                reranked_nodes = await asyncio.to_thread(
                    reranker.postprocess_nodes, retrieved_nodes, query_bundle=QueryBundle(query_for_retrieval)
                )
                # 3. Filter
                final_filtered_nodes = [n for n in reranked_nodes if n.score >= settings.RERANKER_SCORE_THRESHOLD]
                # +++ END: แก้ไข Logic +++
>>>>>>> origin/main
                
                if not final_filtered_nodes:
                    response_source, decision = "NoContext", "RAG_NO_CONTEXT_SCORE"
                    for char in OUT_OF_SCOPE:
                        full_response_text += char
                        yield f"data: {json.dumps({'type': 'token', 'content': char}, ensure_ascii=False)}\n\n"
                        await asyncio.sleep(0.005)
                else:
                    ambiguous_titles = None
<<<<<<< HEAD
                    is_first_turn = not current_chat_history_msgs
                    
                    # --- START: ✅ ใช้ Logic การตัดสินใจแบบ Hybrid ---
                    if is_first_turn:
                        if final_filtered_nodes[0].score > 0.98:
                            ambiguous_titles = None
                        else:
                            ambiguous_titles = check_semantic_ambiguity(final_filtered_nodes)
                    # --- END: ✅ Logic การตัดสินใจ ---
=======
                    if not current_chat_history_msgs:
                        ambiguous_titles = check_semantic_ambiguity(final_filtered_nodes, threshold=3)
>>>>>>> origin/main

                    if ambiguous_titles:
                        response_source = "SemanticAmbiguityClarification"
                        response_parts = [ f"สวัสดีครับ คำถามของคุณ \"{user_query}\" อาจหมายถึงหลายหัวข้อครับ", "เพื่อให้ได้คำตอบที่แม่นยำที่สุด ไม่ทราบว่าคุณหมายถึงเรื่องใดโดยเฉพาะครับ:" ]
                        response_parts.extend([f"• {title}" for title in ambiguous_titles])
                        clarification_text = "\n".join(response_parts)
                        for char in clarification_text:
                            full_response_text += char
                            yield f"data: {json.dumps({'type': 'token', 'content': char}, ensure_ascii=False)}\n\n"
                            await asyncio.sleep(0.005)
                        buffer.put(ChatMessage(role="user", content=user_query))
                        buffer.put(ChatMessage(role="assistant", content=full_response_text))
                    else:
                        retrieved_nodes_preview = [{"score": float(n.score), "metadata": n.metadata, "text_preview": n.text} for n in final_filtered_nodes]
                        
<<<<<<< HEAD
=======
                        is_first_turn = not current_chat_history_msgs
>>>>>>> origin/main
                        if is_first_turn:
                            response_source = "QA"
                            context_str = "\n\n---\n\n".join([node.get_content() for node in final_filtered_nodes])
                            prompt_to_use = FIRST_RAG_PROMPT_TEMPLATE.format(context_str=context_str, question=query_for_retrieval)
                            stream_response = await llm.astream_complete(prompt_to_use)
                            
                            async for token in stream_response:
                                full_response_text += token.delta
                                yield f"data: {json.dumps({'type': 'token', 'content': token.delta}, ensure_ascii=False)}\n\n"
                            buffer.put(ChatMessage(role="user", content=user_query))
                            buffer.put(ChatMessage(role="assistant", content=full_response_text.strip()))
                        else:
                            response_source = "QA"
<<<<<<< HEAD
=======
                            # +++ แก้ไข: เพิ่ม node_postprocessors=[reranker] +++
>>>>>>> origin/main
                            chat_engine = CondensePlusContextChatEngine.from_defaults(
                                retriever=rag_retriever, 
                                llm=llm, 
                                memory=buffer, 
                                context_prompt=CONDENSE_PLUS_CONTEXT_PROMPT_TEMPLATE,
                                node_postprocessors=[reranker]
                            )
                            stream_response = await chat_engine.astream_chat(query_for_retrieval)
                            
                            async for token in stream_response.async_response_gen():
                                full_response_text += token
                                yield f"data: {json.dumps({'type': 'token', 'content': token}, ensure_ascii=False)}\n\n"
                        
                        if final_filtered_nodes:
<<<<<<< HEAD
                            reference_path = list({format_reference(n.metadata) for n in final_filtered_nodes})
=======
                            reference_path = list({format_reference(node.metadata) for node in final_filtered_nodes})
>>>>>>> origin/main
                            await user_memory_manager.set_last_successful_query(session_id, query_for_retrieval)
            
            else: # Handle non-RAG decisions for streaming
                text_to_stream = ""
                if decision == 'ABOUT_BOT': response_source, text_to_stream = "About_Bot", ABOUT_BOT
                elif decision == 'AMBIGUOUS': response_source, text_to_stream = "Ambiguous", "สวัสดีครับ เพื่อให้ได้คำตอบที่ถูกต้อง รบกวนช่วยระบุเพิ่มเติมได้ไหมครับว่าคำถามของคุณเกี่ยวกับเรื่องใดครับ?"
                elif decision == 'OUT_OF_SCOPE': response_source, text_to_stream = "OutOfScope", OUT_OF_SCOPE
                else: status, text_to_stream = "error", f"Error: Invalid decision '{decision}'"
                
                for char in text_to_stream:
                    full_response_text += char
                    yield f"data: {json.dumps({'type': 'token', 'content': char}, ensure_ascii=False)}\n\n"
                    await asyncio.sleep(0.005)

        except Exception as e:
            status, full_response_text = "error", f"An unexpected error occurred: {e}"
            print(f"ERROR in /chat/stream: {e}")
            yield f"data: {json.dumps({'type': 'error', 'content': full_response_text}, ensure_ascii=False)}\n\n"

        if reference_path:
            formatted_references = "\n\nอ้างอิงจาก:\n" + "\n".join([f"- {ref}" for ref in reference_path])
            for char in formatted_references:
                full_response_text += char
                yield f"data: {json.dumps({'type': 'token', 'content': char}, ensure_ascii=False)}\n\n"
                await asyncio.sleep(0.005)

        elapsed = time.time() - start_time
<<<<<<< HEAD
        log_entry = { "query": user_query, "decision": decision, "response": full_response_text.strip(), "elapsed_time": f"{elapsed:.3f}s", "status": status, "reference": reference_path, "retrieved_nodes_preview": retrieved_nodes_preview }
        my_log(session_id, log_entry, type_="chat/stream")

        final_payload = { "type": "final", "session_id": session_id, "query": user_query, 'response': full_response_text.strip(), "source": response_source, "reference": reference_path, "elapsed_time": f"{elapsed:.3f}", "done": True }
=======
        log_entry = { "query": user_query, "decision": decision, "response": full_response_text.strip(), "time_seconds": f"{elapsed:.3f}s", "status": status, "reference": reference_path, "retrieved_nodes_preview": retrieved_nodes_preview }
        my_log(session_id, log_entry, type_="chat/stream")

        final_payload = { "type": "final", "session_id": session_id, "query": user_query, 'response': full_response_text.strip(), "source": response_source, "reference": reference_path, "time_seconds": f"{elapsed:.3f}", "done": True }
>>>>>>> origin/main
        yield f"data: {json.dumps(final_payload, ensure_ascii=False)}\n\n"

    return StreamingResponse(generate_stream_response(), media_type="text/event-stream")