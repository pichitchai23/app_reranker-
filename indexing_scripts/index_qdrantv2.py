import os
import json
import pickle
import asyncio
from pathlib import Path
import pandas as pd
import logging

import psycopg2
from psycopg2.extras import Json
from tqdm import tqdm

import qdrant_client
from qdrant_client import models
from llama_index.vector_stores.qdrant import QdrantVectorStore
from llama_index.core import (
    Settings,
    Document,
    VectorStoreIndex,
    StorageContext,
)
from llama_index.embeddings.huggingface import HuggingFaceEmbedding

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# ==============================================================================
# ⚙️ 1. CONFIGURATION (เหมือนเดิม)
# ==============================================================================
txt_pkl_folder = Path("/home/ai-intern02/champ_RAG/plk_dol_new_path")
md_pkl_folder = Path("/home/ai-intern02/champ_RAG/plk_markdown")
csv_folder = Path("/home/ai-intern02/champ_RAG/csv")

DB_NAME = "dol_project_db"
DB_USER = "postgres"
DB_PASSWORD = "orion23"
DB_HOST = "localhost"
DB_PORT = "5435"
QDRANT_URL = "http://localhost:6337"
QDRANT_COLLECTION = "dol_project_qdrant_db"

# ==============================================================================
#  2. HELPER FUNCTIONS (เหมือนเดิม)
# ==============================================================================
def get_db_connection():
    try:
        conn = psycopg2.connect(
            dbname=DB_NAME, user=DB_USER, password=DB_PASSWORD, host=DB_HOST, port=DB_PORT
        )
        logger.info("✅ เชื่อมต่อฐานข้อมูล PostgreSQL สำเร็จ")
        return conn
    except psycopg2.OperationalError as e:
        logger.error(f"❌ ไม่สามารถเชื่อมต่อฐานข้อมูล PostgreSQL ได้: {e}")
        return None

def load_nodes_from_pkl_folder(pkl_folder: Path, type_label: str) -> list:
    all_docs = []
    file_list = sorted(pkl_folder.glob("*.pkl"))
    for pkl_file in tqdm(file_list, desc=f"Loading {type_label} from .pkl"):
        with open(pkl_file, "rb") as f:
            nodes = pickle.load(f)
            for node in nodes:
                node.metadata["type"] = type_label
                node.metadata["source_file"] = pkl_file.name
                all_docs.append(Document(text=node.text, metadata=node.metadata))
    logger.info(f"โหลด {len(all_docs)} เอกสาร จาก {pkl_folder} (type: {type_label})")
    return all_docs

def load_all_faq_docs(csv_folder: Path) -> list:
    all_faq_docs = []
    exclude_title_files = ["2025.06.24-คำถาม+คำตอบ.csv"]
    file_list = sorted(csv_folder.glob("*.csv"))
    for csv_file in tqdm(file_list, desc="Loading FAQs from .csv"):
        try:
            df = pd.read_csv(csv_file).dropna(subset=["question", "answer", "id"])
            doc_title = None
            if csv_file.name not in exclude_title_files:
                doc_title = csv_file.stem
            for _, row in df.iterrows():
                metadata = {"ans_id": str(row["id"]).strip(), "type": "FAQ", "source_file": csv_file.name}
                if doc_title:
                    metadata["faq_title"] = doc_title
                all_faq_docs.append(Document(text=f"Q: {str(row['question']).strip()}\nA: {str(row['answer']).strip()}", metadata=metadata))
        except Exception as e:
            logger.error(f"ไม่สามารถโหลดไฟล์ CSV '{csv_file.name}': {e}")
    logger.info(f"โหลด FAQ จาก CSV ทั้งหมด {len(all_faq_docs)} รายการ")
    return all_faq_docs

# ==============================================================================
# 🚀 3. MAIN ASYNC SCRIPT
# ==============================================================================
async def main_async_task():
    # --- ขั้นตอนที่ 1: เตรียมการและล้างข้อมูลเก่า ---
    logger.info("--- [ขั้นตอนที่ 1/4] กำลังเตรียมการและล้างข้อมูลเก่า... ---")
    conn = get_db_connection()
    qdrant_client_instance = qdrant_client.QdrantClient(url=QDRANT_URL)
    if not conn: return
    try:
        with conn.cursor() as cur:
            cur.execute("TRUNCATE TABLE knowledge_chunks, knowledge_items RESTART IDENTITY CASCADE;")
        conn.commit()
        logger.info("✅ ล้างตารางใน PostgreSQL สำเร็จ")
        qdrant_client_instance.recreate_collection(
            collection_name=QDRANT_COLLECTION,
            vectors_config=models.VectorParams(size=1024, distance=models.Distance.DOT)
        )
        logger.info(f"✅ สร้าง Qdrant Collection '{QDRANT_COLLECTION}' ใหม่สำเร็จ!")
    except Exception as e:
        logger.error(f"❌ เกิดข้อผิดพลาดระหว่างล้างข้อมูล: {e}", exc_info=True); conn.close(); return

    # --- ขั้นตอนที่ 2: โหลดข้อมูลทั้งหมดจากไฟล์ ---
    logger.info("\n--- [ขั้นตอนที่ 2/4] กำลังโหลดข้อมูลทั้งหมดจากไฟล์... ---")
    docs_from_txt_pkl = load_nodes_from_pkl_folder(txt_pkl_folder, "QA_PKL")
    docs_from_md_pkl = load_nodes_from_pkl_folder(md_pkl_folder, "MD_PKL")
    docs_from_faq = load_all_faq_docs(csv_folder)
    all_docs = docs_from_txt_pkl + docs_from_md_pkl + docs_from_faq
    logger.info(f"✅ โหลดเอกสารทั้งหมด: {len(all_docs)} รายการ")
    if not all_docs: logger.warning("ไม่พบเอกสารให้ดำเนินการต่อ"); conn.close(); return

    # --- ขั้นตอนที่ 3: บันทึกข้อมูลลง PostgreSQL ---
    logger.info("\n--- [ขั้นตอนที่ 3/4] กำลังบันทึกข้อมูลลง PostgreSQL... ---")
    source_path_to_item_id = {} 
    try:
        with conn.cursor() as cur:
            for doc in tqdm(all_docs, desc="Saving to PostgreSQL"):
                source_type = doc.metadata.get("type", "UNKNOWN")
                main_identifier_path = doc.metadata.get("file_path", doc.metadata.get("source_file", "unknown"))

                if main_identifier_path not in source_path_to_item_id:
                    true_file_path_obj = Path(main_identifier_path)
                    title = true_file_path_obj.name
                    source_path_for_db = main_identifier_path
                    
                    # [แก้ไขจุดที่ 1] เพิ่ม field `status` และใส่ค่า 'active' ตอน INSERT
                    cur.execute(
                        "INSERT INTO knowledge_items (source_type, title, source_path, status) VALUES (%s, %s, %s, %s) RETURNING id",
                        (source_type, title, source_path_for_db, 'active')
                    )
                    item_id = cur.fetchone()[0]
                    source_path_to_item_id[main_identifier_path] = item_id
                
                item_id = source_path_to_item_id[main_identifier_path]

                # [แก้ไขจุดที่ 2] เพิ่ม `status` เข้าไปใน metadata ของ document ที่จะส่งไป Qdrant
                doc.metadata["status"] = "active"
                doc.metadata["source_file"] = main_identifier_path
                doc.metadata["item_id"] = item_id

                cur.execute(
                    "INSERT INTO knowledge_chunks (knowledge_item_id, chunk_text, metadata) VALUES (%s, %s, %s)",
                    (item_id, doc.text, Json(doc.metadata))
                )
        conn.commit()
        logger.info("✅ บันทึกข้อมูลทั้งหมดลง PostgreSQL สำเร็จ")
    except Exception as e:
        conn.rollback(); logger.error(f"❌ เกิดข้อผิดพลาดระหว่างบันทึกข้อมูลลง PostgreSQL: {e}", exc_info=True)
    finally:
        if conn: conn.close()

    # --- ขั้นตอนที่ 4: สร้าง Index ใน Qdrant ---
    logger.info("\n--- [ขั้นตอนที่ 4/4] กำลังสร้าง Index ใน Qdrant... ---")
    Settings.embed_model = HuggingFaceEmbedding(model_name="BAAI/bge-m3", device="cuda:0")
    Settings.chunk_size = 1000000
    Settings.chunk_overlap = 0
    Settings.excluded_embed_metadata_keys = ["ans_id", "faq_title", "source_file", "item_id", "status"]
    Settings.excluded_llm_metadata_keys = ["ans_id", "faq_title", "source_file", "item_id"]
    Settings.metadata_template = "{key}: {value}"

    vector_store = QdrantVectorStore(client=qdrant_client_instance, collection_name=QDRANT_COLLECTION)
    storage_context = StorageContext.from_defaults(vector_store=vector_store)

    index = VectorStoreIndex.from_documents(documents=all_docs, storage_context=storage_context, show_progress=True)
    
    logger.info("\n🎉🎉🎉 กระบวนการ Indexing ทั้งหมดเสร็จสมบูรณ์! 🎉🎉🎉")
    logger.info(f"ข้อมูลถูกบันทึกลง PostgreSQL และ Qdrant Collection '{QDRANT_COLLECTION}' เรียบร้อยแล้ว")

# --- EXECUTION ---
if __name__ == "__main__":
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            task = loop.create_task(main_async_task())
        else:
            asyncio.run(main_async_task())
    except RuntimeError:
        asyncio.run(main_async_task())