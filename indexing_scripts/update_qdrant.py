# update_scripts/update_qdrant.py (เวอร์ชันสมบูรณ์)

import asyncio
import json
import logging
import os
import pickle
from pathlib import Path

import pandas as pd
import psycopg2
import qdrant_client
from llama_index.core import (Document, Settings, StorageContext,
                              VectorStoreIndex)
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from llama_index.vector_stores.qdrant import QdrantVectorStore
from psycopg2.extras import Json
from tqdm import tqdm

# --- LOGGING ---
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# ==============================================================================
# ⚙️ 1. CONFIGURATION
# ==============================================================================

# [เหมือนเดิม] ใช้ Path เดียวกับสคริปต์หลัก
txt_pkl_folder = Path("/home/ai-intern02/champ_RAG/plk_dol_new_path")
md_pkl_folder = Path("/home/ai-intern02/champ_RAG/plk_markdown")
csv_folder = Path("/home/ai-intern02/champ_RAG/csv")

# --- การตั้งค่าอื่นๆ ยังคงเหมือนเดิม ---
DB_NAME = "dol_project_db"
DB_USER = "postgres"
DB_PASSWORD = "orion23"
DB_HOST = "localhost"
DB_PORT = "5435"
QDRANT_URL = "http://localhost:6337"
QDRANT_COLLECTION = "dol_project_qdrant_db"
EMBED_MODEL_NAME = "BAAI/bge-m3"

# ==============================================================================
#  2. HELPER FUNCTIONS
# ==============================================================================
def get_db_connection():
    try:
        conn = psycopg2.connect(dbname=DB_NAME, user=DB_USER, password=DB_PASSWORD, host=DB_HOST, port=DB_PORT)
        return conn
    except psycopg2.OperationalError as e:
        logger.error(f"❌ ไม่สามารถเชื่อมต่อฐานข้อมูล PostgreSQL ได้: {e}")
        return None

def scan_pkl_files(pkl_folder: Path, type_label: str) -> list:
    """สแกนหาไฟล์ .pkl และสร้าง Document จำลองเพื่อใช้ตรวจสอบ"""
    all_docs = []
    if not pkl_folder.exists(): return []
    file_list = sorted(pkl_folder.glob("*.pkl"))
    for pkl_file in file_list:
        with open(pkl_file, "rb") as f:
            nodes = pickle.load(f)
            if nodes:
                first_node_meta = nodes[0].metadata
                mock_doc = Document(
                    text="",
                    metadata={
                        "type": type_label,
                        "pkl_file_path": pkl_file,
                        "file_path": first_node_meta.get("file_path", pkl_file.name),
                    }
                )
                all_docs.append(mock_doc)
    return all_docs

def scan_csv_files(csv_folder: Path) -> list:
    """สแกนหาไฟล์ .csv และสร้าง Document จำลองเพื่อใช้ตรวจสอบ"""
    all_faq_docs = []
    if not csv_folder.exists(): return []
    file_list = sorted(csv_folder.glob("*.csv"))
    for csv_file in file_list:
        mock_doc = Document(
            text="",
            metadata={
                "type": "FAQ",
                "csv_file_path": csv_file,
                "file_path": csv_file.name,
            }
        )
        all_faq_docs.append(mock_doc)
    return all_faq_docs

# ==============================================================================
# 🚀 3. MAIN UPDATE SCRIPT
# ==============================================================================
async def main_update_task():
    logger.info("--- 🟢 เริ่มกระบวนการอัปเดตข้อมูล (Update Mode) ---")
    conn = get_db_connection()
    qdrant_client_instance = qdrant_client.QdrantClient(url=QDRANT_URL)
    if not conn: return

    # --- ขั้นตอนที่ 1: สแกนหาไฟล์ทั้งหมดในโฟลเดอร์ต้นทาง ---
    logger.info("\n--- [ขั้นตอนที่ 1/3] กำลังสแกนหาไฟล์ทั้งหมดจากโฟลเดอร์ต้นทาง... ---")
    all_potential_docs = scan_pkl_files(txt_pkl_folder, "QA_PKL")
    all_potential_docs.extend(scan_pkl_files(md_pkl_folder, "MD_PKL"))
    all_potential_docs.extend(scan_csv_files(csv_folder))
    logger.info(f"🔍 สแกนพบไฟล์ทั้งหมด {len(all_potential_docs)} ไฟล์")
    
    docs_to_process = []
    # --- ขั้นตอนที่ 2: ตรวจสอบว่าไฟล์ไหนเป็นไฟล์ใหม่ที่ยังไม่มีในระบบ ---
    logger.info("\n--- [ขั้นตอนที่ 2/3] กำลังตรวจสอบไฟล์ใหม่... ---")
    try:
        with conn.cursor() as cur:
            for doc in tqdm(all_potential_docs, desc="Checking for new files"):
                source_path = doc.metadata.get("file_path")
                cur.execute("SELECT id FROM knowledge_items WHERE source_path = %s", (source_path,))
                if not cur.fetchone():
                    docs_to_process.append(doc)
        
        if not docs_to_process:
            logger.info("✅ ไม่พบไฟล์ใหม่สำหรับอัปเดต ทุกอย่างเป็นปัจจุบันแล้ว สิ้นสุดการทำงาน")
            conn.close(); return
        
        logger.info(f"💡 พบไฟล์ใหม่ {len(docs_to_process)} รายการ จะเริ่มทำการ Indexing...")

        # --- ขั้นตอนที่ 3: ประมวลผลและเพิ่มไฟล์ใหม่เข้าระบบ ---
        final_nodes_to_index = []
        with conn.cursor() as cur:
            for doc_meta in tqdm(docs_to_process, desc="Processing new files"):
                source_path = doc_meta.metadata['file_path']
                source_type = doc_meta.metadata['type']
                title = Path(source_path).name

                cur.execute(
                    "INSERT INTO knowledge_items (source_type, title, source_path, status) VALUES (%s, %s, %s, %s) RETURNING id",
                    (source_type, title, source_path, 'active')
                )
                item_id = cur.fetchone()[0]

                nodes = []
                if "pkl_file_path" in doc_meta.metadata:
                    with open(doc_meta.metadata["pkl_file_path"], "rb") as f:
                        nodes = pickle.load(f)
                elif "csv_file_path" in doc_meta.metadata:
                    df = pd.read_csv(doc_meta.metadata["csv_file_path"]).dropna(subset=["question", "answer", "id"])
                    for _, row in df.iterrows():
                        node_meta = {"ans_id": str(row["id"]).strip(), "type": "FAQ", "faq_title": title}
                        nodes.append(Document(text=f"Q: {row['question'].strip()}\nA: {row['answer'].strip()}", metadata=node_meta))

                for node in nodes:
                    node.metadata["item_id"] = item_id
                    node.metadata["source_file"] = source_path
                    cur.execute(
                        "INSERT INTO knowledge_chunks (knowledge_item_id, chunk_text, metadata) VALUES (%s, %s, %s)",
                        (item_id, node.text, Json(node.metadata))
                    )
                final_nodes_to_index.extend(nodes)
        conn.commit()
        logger.info(f"✅ บันทึกข้อมูลใหม่ {len(final_nodes_to_index)} chunks ลง PostgreSQL สำเร็จ")

    except Exception as e:
        conn.rollback()
        logger.error(f"❌ เกิดข้อผิดพลาดระหว่างประมวลผล DB: {e}", exc_info=True)
        return
    finally:
        if conn: conn.close()

    # --- ขั้นตอนที่ 4: เพิ่มข้อมูลใหม่เข้าสู่ Index เดิมใน Qdrant ---
    logger.info("\n--- [ขั้นตอนที่ 3/3] กำลังเพิ่มข้อมูลใหม่เข้าสู่ Qdrant... ---")
    
    # --- การตั้งค่า LlamaIndex ทั้งหมด (สำคัญมาก) ---
    Settings.embed_model = HuggingFaceEmbedding(model_name=EMBED_MODEL_NAME, device="cuda:0")
    Settings.chunk_size = 1000000
    Settings.chunk_overlap = 0
    Settings.excluded_embed_metadata_keys = ["ans_id", "faq_title", "source_file", "item_id"]
    Settings.excluded_llm_metadata_keys = ["ans_id", "faq_title", "source_file", "item_id"]
    Settings.metadata_template = "{key}: {value}"

    # --- ตรรกะการอัปเดต Qdrant ---
    vector_store = QdrantVectorStore(client=qdrant_client_instance, collection_name=QDRANT_COLLECTION)
    index = VectorStoreIndex.from_vector_store(vector_store=vector_store)

    logger.info(f"กำลังจะเพิ่มข้อมูล {len(final_nodes_to_index)} nodes เข้าสู่ Index เดิม...")
    index.insert_nodes(final_nodes_to_index, show_progress=True)
    
    logger.info("\n🎉🎉🎉 กระบวนการอัปเดตข้อมูลทั้งหมดเสร็จสมบูรณ์! 🎉🎉🎉")

# --- EXECUTION ---
if __name__ == "__main__":
    asyncio.run(main_update_task())