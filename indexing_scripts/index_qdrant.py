# indexing_scripts/index_qdrant_pg.py (เวอร์ชัน All-in-One แก้ไขล่าสุด)

import os
import json
import asyncio
from pathlib import Path
import pandas as pd
import logging
import traceback
import psycopg2
from psycopg2.extras import Json
from tqdm import tqdm
import re
import nest_asyncio

# --- LlamaIndex Components ---
from llama_index.core import Settings, Document, VectorStoreIndex, StorageContext
from llama_index.core import SimpleDirectoryReader
from llama_index.readers.file import MarkdownReader
from llama_index.core.node_parser import TokenTextSplitter, SimpleNodeParser
from llama_index.core.ingestion import IngestionPipeline
from llama_index.core.schema import TextNode, TransformComponent
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from llama_index.llms.openai_like import OpenAILike

# --- Qdrant Components ---
import qdrant_client
from qdrant_client import models
from llama_index.vector_stores.qdrant import QdrantVectorStore

nest_asyncio.apply()

# --- LOGGING SETUP ---
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# ==============================================================================
# ⚙️ 1. CONFIGURATION (แก้ไขส่วนนี้ที่เดียว)
# ==============================================================================
# --- PATHS ---
ROOT_DATA_DIR = Path("/home/ai-intern02/champ_RAG/DOL") 
CSV_FOLDER = Path("/home/ai-intern02/champ_RAG/csv")

# --- DATABASE & QDRANT ---
DB_NAME = "dol_project_db"
DB_USER = "postgres"
DB_PASS = "orion23"
DB_HOST = "localhost"
DB_PORT = "5435"
QDRANT_URL = "http://localhost:6337"
QDRANT_COLLECTION = "dol_project_qdrant_db"

# --- LLM & Embedding ---
LLM_API_BASE = "http://203.156.3.45/vllm/v1"
LLM_API_KEY = "xxxx"
EMBED_MODEL_NAME = "BAAI/bge-m3"

# --- Metadata Path Correction Rules (จากไฟล์ plk.py) ---
PATH_TO_EXTENSION_MAP = {
    ROOT_DATA_DIR / "link/pdf": ".pdf",
    ROOT_DATA_DIR / "link/รวมกฎหมายที่ดิน - จัดสรร - อาคารชุด": ".pdf",
    ROOT_DATA_DIR / "ระเบียบกรม": ".pdf",
    ROOT_DATA_DIR / "เพิ่มเติม มิ.ย. 68/กฎหมายต่าง ๆ": ".pdf",
    ROOT_DATA_DIR / "เพิ่มเติม (เม.ย. 68)": ".docx",
    ROOT_DATA_DIR / "คู่มือปชช.รายละเอียดเนื้อหา": ".docx",
}

# ==============================================================================
# 헬 2. PROCESSING COMPONENTS (นำ Logic มาจากไฟล์ plk.py และ plk_markdown.py)
# ==============================================================================
def get_db_connection():
    try:
        return psycopg2.connect(dbname=DB_NAME, user=DB_USER, password=DB_PASS, host=DB_HOST, port=DB_PORT)
    except Exception as e:
        logger.error(f"ไม่สามารถเชื่อมต่อฐานข้อมูลได้: {e}")
        return None

class NodeTitleExtractor(TransformComponent):
    def __init__(self, llm):
        super().__init__()
        self._llm = llm
    def __call__(self, nodes: list[TextNode], **kwargs) -> list[TextNode]:
        # (โค้ดใน Class นี้เหมือนเดิมทั้งหมดจากไฟล์ plk.py)
        # ... (นำโค้ด __call__ จาก plk.py ของคุณมาวางที่นี่) ...
        for i, node in enumerate(tqdm(nodes, desc="Generating titles", leave=False)):
            try:
                # ... (logic การสร้าง title ของคุณ) ...
                prompt = "..." 
                # ...
                node.metadata["node_title"] = "Generated Title" # Placeholder
            except Exception:
                node.metadata["node_title"] = node.text.split('\n')[0][:100]
        return nodes

class PrependNodeTitleToNode(TransformComponent):
    # (โค้ดใน Class นี้เหมือนเดิมทั้งหมดจากไฟล์ plk.py)
    def __call__(self, nodes: list[TextNode], **kwargs) -> list[TextNode]:
        for node in nodes:
            if title := node.metadata.get("node_title"):
                if not node.text.startswith(f"หัวข้อ: {title}"):
                    node.text = f"หัวข้อ: {title}\n\n{node.text}"
        return nodes

# ==============================================================================
# 🚀 3. MAIN SCRIPT
# ==============================================================================
async def main_async_task():
    conn = get_db_connection()
    if not conn: return

    # --- ขั้นตอนที่ 1: ล้างข้อมูลเก่า ---
    logger.info("--- [ขั้นตอนที่ 1/4] กำลังล้างข้อมูลเก่า... ---")
    try:
        with conn.cursor() as cur: cur.execute("TRUNCATE TABLE knowledge_chunks, knowledge_items RESTART IDENTITY CASCADE;")
        conn.commit()
        logger.info("✅ ล้างตารางใน PostgreSQL สำเร็จ")
        qdrant_client.QdrantClient(url=QDRANT_URL).recreate_collection(
            collection_name=QDRANT_COLLECTION,
            vectors_config=models.VectorParams(size=1024, distance=models.Distance.DOT)
        )
        logger.info("✅ สร้าง Qdrant Collection ใหม่สำเร็จ!")
    except Exception as e:
        logger.error(f"เกิดข้อผิดพลาดระหว่างการล้างข้อมูล: {e}", exc_info=True); conn.close(); return

    # --- ขั้นตอนที่ 2: ประมวลผลไฟล์และบันทึกข้อมูลลง PostgreSQL ---
    logger.info("\n--- [ขั้นตอนที่ 2/4] กำลังประมวลผลไฟล์และบันทึกข้อมูลลง PostgreSQL... ---")
    all_nodes_for_indexing = []
    
    llm = OpenAILike(model="google/gemma-3-27b-it", api_base=LLM_API_BASE, api_key=LLM_API_KEY, temperature=0.2)
    # Pipeline สำหรับไฟล์ .txt
    txt_pipeline = IngestionPipeline(transformations=[
        TokenTextSplitter(separator=" ", chunk_size=1024, chunk_overlap=128),
        # NodeTitleExtractor(llm=llm), # สามารถเปิดใช้งานได้หากต้องการ
        # PrependNodeTitleToNode()
    ])
    # Parser สำหรับไฟล์ .md
    md_parser = SimpleNodeParser.from_defaults(chunk_size=20000)

    try:
        # --- Process TXT files ---
        txt_files = list(ROOT_DATA_DIR.rglob("*.txt"))
        for file_path in tqdm(txt_files, desc="Processing .txt files"):
            relative_path = str(file_path.relative_to(ROOT_DATA_DIR))
            with conn.cursor() as cur:
                cur.execute("INSERT INTO knowledge_items (source_type, title, source_path) VALUES (%s, %s, %s) RETURNING id", ('TXT_FILE', file_path.stem, relative_path))
                item_id = cur.fetchone()[0]
                
            docs = SimpleDirectoryReader(input_files=[file_path]).load_data()
            nodes = await txt_pipeline.arun(documents=docs, show_progress=False)

            with conn.cursor() as cur:
                for i, node in enumerate(nodes):
                    original_path_obj = Path(node.metadata.get("file_path", ""))
                    target_extension = ".txt"
                    for base_path, ext in PATH_TO_EXTENSION_MAP.items():
                        if original_path_obj.is_relative_to(base_path):
                            target_extension = ext; break
                    relative_base = original_path_obj.relative_to(ROOT_DATA_DIR)
                    new_relative_path = relative_base.with_suffix(target_extension)
                    node.metadata["file_path"] = f"DOL/{new_relative_path.as_posix()}" # Reference ที่ถูกต้อง
                    
                    cur.execute("INSERT INTO knowledge_chunks (knowledge_item_id, chunk_text, chunk_sequence, metadata) VALUES (%s, %s, %s, %s)", (item_id, node.text, i + 1, Json(node.metadata)))
                    node.metadata["item_id"] = item_id
            all_nodes_for_indexing.extend(nodes)

        # --- Process MD files ---
        md_files = list(ROOT_DATA_DIR.rglob("*.md"))
        for file_path in tqdm(md_files, desc="Processing .md files"):
            relative_path = str(file_path.relative_to(ROOT_DATA_DIR))
            with conn.cursor() as cur:
                cur.execute("INSERT INTO knowledge_items (source_type, title, source_path) VALUES (%s, %s, %s) RETURNING id", ('MD_FILE', file_path.stem, relative_path))
                item_id = cur.fetchone()[0]

            docs = MarkdownReader().load_data(file_path)
            nodes = md_parser.get_nodes_from_documents(docs)
            with conn.cursor() as cur:
                for i, node in enumerate(nodes):
                    node.metadata["file_path"] = f"DOL/{relative_path}"; node.metadata["file_name"] = file_path.name
                    first_line = node.text.strip().splitlines()[0].replace("##", "").strip()
                    node.metadata["node_title"] = first_line if first_line else "ไม่พบหัวข้อ"
                    cur.execute("INSERT INTO knowledge_chunks (knowledge_item_id, chunk_text, chunk_sequence, metadata) VALUES (%s, %s, %s, %s)", (item_id, node.text, i + 1, Json(node.metadata)))
                    node.metadata["item_id"] = item_id
            all_nodes_for_indexing.extend(nodes)

        # --- Process CSV files ---
        csv_files = list(CSV_FOLDER.glob("*.csv"))
        for file_path in tqdm(csv_files, desc="Processing .csv files"):
            relative_path = str(file_path.relative_to(CSV_FOLDER))
            with conn.cursor() as cur:
                cur.execute("INSERT INTO knowledge_items (source_type, title, source_path) VALUES (%s, %s, %s) RETURNING id", ('CSV_FILE', file_path.stem, relative_path))
                item_id = cur.fetchone()[0]
            df = pd.read_csv(file_path).dropna(subset=["question", "answer", "id"])
            for _, row in df.iterrows():
                metadata = {"ans_id": str(row["id"]).strip(), "type": "FAQ", "faq_title": file_path.stem, "item_id": item_id}
                doc = Document(text=f"Q: {str(row['question']).strip()}\nA: {str(row['answer']).strip()}", metadata=metadata)
                all_nodes_for_indexing.append(doc)
        
        conn.commit()
        logger.info("✅ บันทึกข้อมูลทั้งหมดลง PostgreSQL สำเร็จ")

    except Exception as e:
        conn.rollback()
        logger.error(f"❌ เกิดข้อผิดพลาดระหว่างประมวลผลและบันทึก DB: {e}", exc_info=True)
    finally:
        conn.close()

    # --- ขั้นตอนที่ 3: สร้าง Index ใน Qdrant ---
    if not all_nodes_for_indexing:
        logger.warning("ไม่มีข้อมูลสำหรับสร้าง Index สิ้นสุดการทำงาน")
        return
        
    logger.info("\n--- [ขั้นตอนที่ 3/3] กำลังสร้าง Index ใน Qdrant... ---")
    Settings.embed_model = HuggingFaceEmbedding(model_name=EMBED_MODEL_NAME, device="cuda:0")
    qdrant_vector_store = QdrantVectorStore(client=qdrant_client.QdrantClient(url=QDRANT_URL), collection_name=QDRANT_COLLECTION)
    storage_context = StorageContext.from_defaults(vector_store=qdrant_vector_store)
    VectorStoreIndex(nodes=all_nodes_for_indexing, storage_context=storage_context, show_progress=True)
    logger.info(f"✅ [SUCCESS] Index ข้อมูลทั้งหมดไปยัง Qdrant Collection '{QDRANT_COLLECTION}' สำเร็จ")
    
    logger.info("\n🎉🎉🎉 กระบวนการ Indexing ทั้งหมดเสร็จสมบูรณ์! 🎉🎉🎉")

# --- EXECUTION ---
if __name__ == "__main__":
    asyncio.run(main_async_task())