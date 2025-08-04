# admin_panel/dashboard.py

import streamlit as st
import pandas as pd
import json
import subprocess
import sys
import os
from pathlib import Path
import traceback

# [แก้ไข] นำเข้า SQLAlchemy และฟังก์ชัน text
from sqlalchemy import create_engine, text

# ==============================================================================
# 0. CONFIGURATION
# ==============================================================================

st.set_page_config(page_title="DOL AI-din Control Panel", layout="wide")

# --- Database Configuration ---
DB_NAME = "dol_project_db"
DB_USER = "postgres"
DB_PASS = "orion23"
DB_HOST = "localhost"
DB_PORT = "5435"
DATABASE_URL = f"postgresql+psycopg2://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

# --- Paths Configuration ---
PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PROJECT_ROOT / "indexing_scripts"
CHATBOT_LOG_DIR = Path("/home/ai-intern02/champ_RAG/session")

# --- Script Paths ---
INDEX_MANAGER_SCRIPT = SCRIPTS_DIR / "index_manager.py"

# ==============================================================================
# 1. HELPER FUNCTIONS
# ==============================================================================

@st.cache_resource
def get_db_engine():
    """สร้าง SQLAlchemy engine สำหรับอ่านข้อมูล (Read-only)"""
    try:
        engine = create_engine(DATABASE_URL)
        return engine
    except Exception as e:
        st.error(f"ไม่สามารถสร้าง DB Engine ของ SQLAlchemy ได้: {e}")
        return None

# [เปลี่ยนแนวทาง] ฟังก์ชันสำหรับอัปเดตสถานะโดยเฉพาะ
def update_all_item_statuses(items_to_save: list) -> bool:
    """
    สร้าง Connection ใหม่เพื่อบันทึกสถานะของทุกรายการที่แสดงผล
    รับ list of dicts จาก edited_df.to_dict('records')
    """
    engine = create_engine(DATABASE_URL)
    with engine.connect() as conn:
        transaction = conn.begin()
        try:
            update_query = text("UPDATE knowledge_items SET status = :status, updated_at = NOW() WHERE id = :id")
            # แปลง list of dicts ให้อยู่ในรูปแบบที่ conn.execute ต้องการ
            update_params = [
                {"status": item['status'], "id": item['id']}
                for item in items_to_save
            ]
            conn.execute(update_query, update_params)
            transaction.commit()
            return True
        except Exception as e:
            transaction.rollback()
            st.error(f"Database Save Error: {e}")
            return False

def run_script_and_stream_output(script_path, title, args=None):
    st.info(f"🚀 Starting: {title}")
    output_container = st.empty()
    full_log = ""
    command = [sys.executable, str(script_path)]
    if args: command.extend(args)
    try:
        process = subprocess.Popen(
            command, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, encoding='utf-8', bufsize=1
        )
        for line in iter(process.stdout.readline, ''):
            full_log += line
            output_container.code(full_log, language="log")
        process.stdout.close()
        rc = process.wait()
        if rc == 0: st.success(f"✅ {title} Completed successfully!")
        else: st.error(f"❌ {title} failed with return code: {rc}")
    except Exception as e:
        st.error(f"Failed to run script {script_path}: {e}")
        st.code(traceback.format_exc())

# ==============================================================================
# 2. SIDEBAR NAVIGATION
# ==============================================================================
with st.sidebar:
    st.title("เมนูหลัก")
    page_options = ["📊 แดชบอร์ด", "🗂️ จัดการองค์ความรู้", "📜 Log Viewer"]
    page = st.radio("เลือกหน้า", page_options, label_visibility="collapsed")

# ==============================================================================
# 3. PAGES
# ==============================================================================

engine = get_db_engine()

if page == "📊 แดชบอร์ด":
    st.title("📊 แดชบอร์ดภาพรวม")
    if st.button("รีเฟรช"): st.rerun()
    col1, col2, col3 = st.columns(3)
    if engine:
        with engine.connect() as conn:
            active_items = pd.read_sql(text("SELECT COUNT(*) FROM knowledge_items WHERE status = 'active';"), conn).iloc[0,0]
            col1.metric("📚 เอกสาร (Active)", f"{active_items:,}")
            inactive_items = pd.read_sql(text("SELECT COUNT(*) FROM knowledge_items WHERE status = 'inactive';"), conn).iloc[0,0]
            col2.metric("🗑️ ในถังขยะ (Inactive)", f"{inactive_items:,}")
            total_chunks = pd.read_sql(text("SELECT COUNT(*) FROM knowledge_chunks;"), conn).iloc[0,0]
            col3.metric("🧩 จำนวน Chunks ในระบบ", f"{total_chunks:,}")

elif page == "🗂️ จัดการองค์ความรู้":
    st.title("🗂️ จัดการองค์ความรู้ (CRUD & Sync)")
    col1, col2 = st.columns([2, 1])
    with col2:
        st.markdown("#### ควบคุม Vector Database")
        if st.button("🔄 ซิงค์ข้อมูล (Sync Index)", type="primary", use_container_width=True, help="เพิ่มข้อมูล Active ใหม่ และลบข้อมูล Inactive ออกจาก Vector DB"):
            with st.spinner("กำลังซิงค์ข้อมูลกับ Vector Database..."):
                run_script_and_stream_output(INDEX_MANAGER_SCRIPT, "กำลังซิงค์ Index")
            if 'items_df' in st.session_state: del st.session_state.items_df
            st.rerun()
    with col1:
        st.markdown("#### ตารางจัดการข้อมูล")
        if st.button("🔄 รีเฟรชข้อมูล", use_container_width=True, key="refresh_data"):
            if 'items_df' in st.session_state: del st.session_state.items_df
            st.rerun()

    if engine:
        if 'items_df' not in st.session_state:
            st.session_state.items_df = pd.read_sql("SELECT id, source_type, status, title, source_path, updated_at FROM knowledge_items ORDER BY id DESC", engine)

        edited_df = st.data_editor(
            st.session_state.items_df.copy(),
            column_config={
                "id": st.column_config.NumberColumn("ID", disabled=True),
                "source_type": st.column_config.TextColumn("ประเภท", disabled=True),
                "status": st.column_config.SelectboxColumn("สถานะ", options=["active", "inactive"], required=True),
                "title": st.column_config.TextColumn("ชื่อไฟล์ (หัวข้อ)", width="large", disabled=True),
                "source_path": st.column_config.TextColumn("Path ที่แท้จริง", width="large", disabled=True),
                "updated_at": st.column_config.DatetimeColumn("อัปเดตล่าสุด", format="YYYY-MM-DD HH:mm:ss", disabled=True)
            },
            hide_index=True, use_container_width=True, key="data_editor_crud"
        )

        if st.button("💾 บันทึกการเปลี่ยนแปลงสถานะ", use_container_width=True):
            # [ตรรกะใหม่] ไม่ต้องเปรียบเทียบ แต่ให้บันทึกข้อมูลทั้งหมดจาก edited_df เลย
            items_to_save = edited_df.to_dict('records')
            
            with st.spinner("Saving all changes..."):
                success = update_all_item_statuses(items_to_save)

            if success:
                st.success(f"บันทึกข้อมูลทั้งหมดสำเร็จ!")
                del st.session_state.items_df # ล้าง state เพื่อบังคับโหลดใหม่
                st.rerun()
            else:
                st.error("การบันทึกข้อมูลล้มเหลว กรุณาตรวจสอบ Log")

    st.divider()
    st.subheader("🔍 ตรวจสอบหน่วยข้อมูลย่อย (Chunk Viewer)")
    item_id_to_view = st.number_input("ใส่ ID ของเอกสารที่ต้องการดู", min_value=1, step=1, key="chunk_viewer_input")
    if st.button("🔬 แสดง Chunks", use_container_width=True):
        if engine and item_id_to_view:
            query = text("SELECT id, chunk_sequence, chunk_text, metadata FROM knowledge_chunks WHERE knowledge_item_id = :item_id ORDER BY id")
            chunks_df = pd.read_sql(query, engine, params={"item_id": item_id_to_view})
            
            if not chunks_df.empty:
                st.success(f"พบ {len(chunks_df)} Chunks สำหรับ ID: {item_id_to_view}")
                for _, row in chunks_df.iterrows():
                    chunk_id, seq, text_content, meta = row['id'], row['chunk_sequence'], row['chunk_text'], row['metadata']
                    title_text = meta.get('node_title', 'N/A')
                    with st.expander(f"Chunk ID: {chunk_id} (Seq: {seq}) - {title_text}"):
                        st.text_area(f"Chunk Content {chunk_id}", text_content, height=200, disabled=True, key=f"chunk_{chunk_id}")
            else:
                st.warning(f"ไม่พบ Chunks สำหรับ ID: {item_id_to_view}")

elif page == "📜 Log Viewer":
    st.title("📜 Log Viewer")
    # ... (ส่วนนี้เหมือนเดิม) ...
    if not CHATBOT_LOG_DIR.is_dir():
        st.error(f"ไม่พบโฟลเดอร์ Log ที่: {CHATBOT_LOG_DIR}")
    else:
        log_files = sorted(
            [f for f in CHATBOT_LOG_DIR.iterdir() if '.jsonl' in f.name and f.is_file()],
            key=os.path.getmtime,
            reverse=True
        )
        if not log_files:
            st.warning("ไม่พบไฟล์ Log (.jsonl) ในโฟลเดอร์")
        else:
            selected_log_file = st.selectbox(
                "เลือกไฟล์ Log ที่ต้องการดู:", options=log_files, format_func=lambda p: p.name
            )
            if selected_log_file:
                try:
                    st.info(f"กำลังแสดงข้อมูลจาก: `{selected_log_file.name}`")
                    with open(selected_log_file, 'r', encoding='utf-8') as f:
                        logs = [json.loads(line) for line in f if line.strip()]
                    df = pd.DataFrame(logs)
                    df['asctime'] = pd.to_datetime(df['asctime'])
                    df = df.sort_values(by='asctime', ascending=False)
                    st.dataframe(df, use_container_width=True)
                except Exception as e:
                    st.error(f"เกิดข้อผิดพลาดในการอ่านหรือประมวลผลไฟล์ Log: {e}")
                    st.code(traceback.format_exc())