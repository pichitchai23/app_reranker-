import asyncio
from typing import Dict, Any
from llama_index.core.memory import ChatMemoryBuffer
from utils.logging_config import logger

class UserChatMemory:
    def __init__(self, token_limit: int = 8000):
        self.user_memories: Dict[str, Dict[str, Any]] = {}
        self.token_limit = token_limit
        self._lock = asyncio.Lock()

    def _get_or_create_memory_data_internal(self, session_id: str) -> Dict[str, Any]:
        if session_id not in self.user_memories:
            self.user_memories[session_id] = {
                "buffer": ChatMemoryBuffer.from_defaults(token_limit=self.token_limit),
                "last_successful_query": None
            }
        return self.user_memories[session_id]

    async def get_memory_data(self, session_id: str) -> Dict[str, Any]:
        async with self._lock:
            return self._get_or_create_memory_data_internal(session_id)

    async def get_buffer(self, session_id: str) -> ChatMemoryBuffer:
        async with self._lock:
            memory_data = self._get_or_create_memory_data_internal(session_id)
            return memory_data["buffer"]

    async def set_last_successful_query(self, session_id: str, query: str):
        async with self._lock:
            memory_data = self._get_or_create_memory_data_internal(session_id)
            memory_data["last_successful_query"] = query
<<<<<<< HEAD
            # logger.info(f"Last successful query context set to -> '{query}'", extra={"session_id": session_id, "type": "memory_update"})
=======
            logger.info(f"Last successful query context set to -> '{query}'", extra={"session_id": session_id, "type": "memory_update"})
>>>>>>> origin/main


    async def reset_memory(self, session_id: str):
        async with self._lock:
            if session_id in self.user_memories:
                self.user_memories[session_id] = {
                    "buffer": ChatMemoryBuffer.from_defaults(token_limit=self.token_limit),
                    "last_successful_query": None
                }
<<<<<<< HEAD
                # logger.info(f"Memory reset for session_id: {session_id}", extra={"session_id": session_id, "type": "memory_reset"})
=======
                logger.info(f"Memory reset for session_id: {session_id}", extra={"session_id": session_id, "type": "memory_reset"})
>>>>>>> origin/main


user_memory_manager = UserChatMemory()