import os
import json
import time
import pickle
import traceback
import nest_asyncio
from pathlib import Path
from llama_index.core import SimpleDirectoryReader, Settings, Document
from llama_index.core.node_parser import TokenTextSplitter
from llama_index.core.ingestion import IngestionPipeline
from llama_index.llms.openai_like import OpenAILike
import hashlib
import asyncio
from llama_index.core.schema import TextNode, TransformComponent
from tqdm.asyncio import tqdm
import re

nest_asyncio.apply()

# --- OLD PATH CONFIG ---
INPUT_DIR = Path("/home/ai-intern02/champ_RAG")
# ✅ แก้ไข DOC_PATH ให้ชี้ไปที่โฟลเดอร์ DOL หลัก
DOC_PATH = INPUT_DIR / "DOL" 
PROGRESS_FILE = "/home/ai-intern02/champ_RAG/json/july_dol_new_path.json"
OUTPUT_DIR = "/home/ai-intern02/champ_RAG/plk_dol_new_path"
os.makedirs(OUTPUT_DIR, exist_ok=True)


# ✅ --- START: NEW PATH CONFIG FOR METADATA ---
# กำหนดกฎการแปลงนามสกุลไฟล์ตามโฟลเดอร์ต้นทาง
# เราจะใช้ Path object เพื่อให้การเปรียบเทียบแม่นยำขึ้น
PATH_TO_EXTENSION_MAP = {
    DOC_PATH / "link/pdf": ".pdf",
    DOC_PATH / "link/รวมกฎหมายที่ดิน - จัดสรร - อาคารชุด": ".pdf",
    DOC_PATH / "ระเบียบกรม": ".pdf",
    DOC_PATH / "เพิ่มเติม มิ.ย. 68/กฎหมายต่าง ๆ": ".pdf",
    DOC_PATH / "เพิ่มเติม (เม.ย. 68)": ".docx",
    DOC_PATH / "คู่มือปชช.รายละเอียดเนื้อหา": ".docx",
}
# ✅ --- END: NEW PATH CONFIG ---


RETRY_LIMIT = 10
RETRY_DELAY = 5  # seconds

# --- LOAD PROGRESS ---
if os.path.exists(PROGRESS_FILE):
    with open(PROGRESS_FILE, "r") as f:
        completed_files = json.load(f)
else:
    completed_files = {}

# --- LLM CONFIG ---
llm = OpenAILike(
    model="google/gemma-3-27b-it",
    api_base="http://203.156.3.45/vllm/v1",
    api_key="xxxx",  # ← ใส่ API key ของคุณ
    temperature=0.2,
    is_function_calling_model=False,
    max_tokens=300,
)
Settings.llm = llm


class NodeTitleExtractor(TransformComponent):
    def __init__(self, llm):
        super().__init__()
        self._llm = llm

    def __call__(self, nodes: list[TextNode], **kwargs) -> list[TextNode]:
        # (โค้ดใน Class นี้เหมือนเดิมทั้งหมด)
        for i, node in enumerate(tqdm(nodes, desc="Generating titles", leave=False)):
            try:
                text_for_title = node.text
                prompt = (
                    "คุณคือผู้ช่วยแปลและตั้งชื่อหัวข้อสำหรับเอกสารราชการภาษาไทย\n\n"
                    "ต่อไปนี้คือข้อความบางส่วน (chunk) จากเอกสาร เช่น คู่มือประชาชน หรือคำแนะนำขั้นตอนการยื่นคำขอจากหน่วยงานรัฐ:\n\n"
                    f"\"{text_for_title.strip()}\"\n\n"
                    "กรุณา:\n"
                    "1. ช่วยแปลความหมายของเนื้อหานี้ให้อยู่ในรูปแบบของ “ชื่อหัวข้อ” ที่เข้าใจง่าย\n"
                    "2. ใช้ภาษาไทย กระชับ และสื่อสารชัดเจนว่าเนื้อหานี้เกี่ยวข้องกับเรื่องใด\n"
                    "3. ชื่อหัวข้อควรมีคำสำคัญที่ผู้ใช้มักใช้ค้นหา เช่น “การขอใบอนุญาต”, “หลักเกณฑ์”, “วิธีดำเนินการ”, เป็นต้น\n"
                    "4. หลีกเลี่ยงคำทั่วไปที่ไม่สื่อความหมาย เช่น “ข้อมูลทั่วไป” หรือ “รายละเอียดเบื้องต้น”\n"
                    "5. จำกัดความยาวไม่เกิน 1 บรรทัด\n\n"
                    "**กรุณาตอบกลับเฉพาะชื่อหัวข้อที่แปลและสรุปแล้วเท่านั้น โดยไม่ต้องมีคำอธิบายเพิ่มเติม**"
                )
                
                async def get_title_async():
                    try:
                        response = await self._llm.acomplete(prompt)
                        return response
                    except Exception as e:
                        return "ไม่สามารถสร้างชื่อหัวข้อได้"

                response = asyncio.run(get_title_async())
                
                if hasattr(response, 'text'):
                    node_title = str(response.text).strip()
                elif hasattr(response, 'content'):
                    node_title = str(response.content).strip()
                else:
                    node_title = str(response).strip()
                
                node_title = node_title.replace('\n', ' ').replace('\r', ' ')
                node_title = ' '.join(node_title.split())
                
                if len(node_title) > 150:
                    node_title = node_title[:147] + "..."
                
                if not node_title or len(node_title.strip()) == 0:
                    first_sentence = text_for_title.split('\n')[0][:100]
                    node_title = first_sentence if first_sentence else f"หัวข้อที่ {i+1}"

                node.metadata["node_title"] = node_title
                
            except Exception as e:
                fallback_title = node.text.split('\n')[0][:100] if node.text else f"หัวข้อที่ {i+1}"
                node.metadata["node_title"] = fallback_title
                
        return nodes
    
class PrependNodeTitleToNode(TransformComponent):
    def __call__(self, nodes: list[TextNode], **kwargs) -> list[TextNode]:
        for node in nodes:
            if "node_title" in node.metadata and node.metadata["node_title"]:
                title = node.metadata["node_title"]
                if not node.text.startswith(f"หัวข้อ: {title}"):
                    node.text = f"หัวข้อ: {title}\n\n{node.text}"
        return nodes

# --- INGESTION PIPELINE ---
text_splitter = TokenTextSplitter(separator=" ", chunk_size=1024, chunk_overlap=128)
node_title_extractor = NodeTitleExtractor(llm=llm)
prepend_node_title_transform = PrependNodeTitleToNode()

pipeline = IngestionPipeline(transformations=[
    text_splitter,
    node_title_extractor,
    prepend_node_title_transform
])


# --- MAIN LOGIC ---
async def main():
    all_files = list(Path(DOC_PATH).rglob("*.txt"))
    # แก้ไขการกรองไฟล์ที่ทำเสร็จแล้วเล็กน้อยเพื่อความแม่นยำ
    to_process = [
        f for f in all_files 
        if str(f.relative_to(DOC_PATH)).replace("\\", "/") not in completed_files
    ]
    
    if len(to_process) == 0:
        print("🎉 ไม่มีไฟล์ที่ต้องประมวลผล")
        return
    
    total_time_sec, total_kb, processed_count = 0.0, 0.0, 0
    pbar = tqdm(to_process, desc="Processing files", unit="file")
    
    for idx, file_path in enumerate(pbar):
        relative_path_str = str(file_path.relative_to(DOC_PATH)).replace("\\", "/")
        success = False
        start_time = time.time()
        file_size_kb = os.path.getsize(file_path) / 1024.0
        
        pbar.set_description(f"Processing: {relative_path_str[:40]}...")

        for attempt in range(RETRY_LIMIT):
            try:
                # --- ส่วนการดึงเลขหน้า (เหมือนเดิม) ---
                raw_docs = SimpleDirectoryReader(input_files=[str(file_path)]).load_data()
                if not raw_docs:
                    continue

                raw_text = raw_docs[0].text
                base_metadata = raw_docs[0].metadata.copy()
                documents_with_pages = []
                page_pattern = r'(\(หน้า\s*(\d+)\))'
                parts = re.split(page_pattern, raw_text)
                
                current_page_number = "N/A"
                if parts[0].strip():
                    page_metadata = base_metadata.copy()
                    page_metadata["page_number"] = current_page_number
                    documents_with_pages.append(Document(text=parts[0], metadata=page_metadata))

                for i in range(1, len(parts), 3):
                    current_page_number = parts[i+1]
                    content = parts[i+2]
                    if content.strip():
                        page_metadata = base_metadata.copy()
                        page_metadata["page_number"] = current_page_number
                        documents_with_pages.append(Document(text=content, metadata=page_metadata))

                if not documents_with_pages and raw_docs[0].text.strip():
                    raw_docs[0].metadata["page_number"] = "N/A"
                    documents_with_pages = raw_docs
                
                nodes = await pipeline.arun(documents=documents_with_pages, in_place=False, show_progress=False)
                
                # ✅ --- START: แก้ไข Logic การตั้งค่า file_path metadata ---
                for node in nodes:
                    file_path_meta = node.metadata.get("file_path", "")
                    original_path_obj = Path(file_path_meta)

                    target_extension = ".txt"  # นามสกุลเริ่มต้น
                    
                    # ตรวจสอบว่าไฟล์นี้อยู่ในโฟลเดอร์ที่กำหนดไว้ในกฎหรือไม่
                    for base_path, ext in PATH_TO_EXTENSION_MAP.items():
                        if original_path_obj.is_relative_to(base_path):
                            target_extension = ext
                            break # เมื่อเจอกฎแล้วให้ออกจากลูป
                    
                    # สร้าง path ใหม่พร้อมนามสกุลที่ถูกต้อง
                    if file_path_meta.startswith(str(DOC_PATH)):
                        relative_base = original_path_obj.relative_to(DOC_PATH)
                        new_relative_path = relative_base.with_suffix(target_extension)
                        node.metadata["file_path"] = f"DOL/{new_relative_path.as_posix()}"
                # ✅ --- END: แก้ไข Logic ---
                
                short_name = hashlib.sha256(relative_path_str.encode('utf-8')).hexdigest()[:16]
                output_pkl = os.path.join(OUTPUT_DIR, f"{short_name}.pkl")
                with open(output_pkl, "wb") as f:
                    pickle.dump(nodes, f)

                end_time = time.time()
                duration = end_time - start_time
                total_time_sec += duration
                total_kb += file_size_kb
                processed_count += 1

                completed_files[relative_path_str] = {
                    "done": True,
                    "duration_sec": duration,
                    "size_kb": file_size_kb,
                    "finished_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(end_time)),
                    "nodes_count": len(nodes)
                }
                with open(PROGRESS_FILE, "w", encoding="utf-8") as f:
                    json.dump(completed_files, f, indent=2, ensure_ascii=False)

                pbar.set_postfix({'nodes': len(nodes), 'size': f"{file_size_kb:.1f}KB", 'time': f"{duration:.1f}s"})
                success = True
                break

            except Exception as e:
                if attempt == RETRY_LIMIT - 1:
                    pbar.write(f"❌ Error with {relative_path_str}: {str(e)}")
                    pbar.write(traceback.format_exc())
                await asyncio.sleep(RETRY_DELAY)
                
        if not success:
            pbar.write(f"⛔ Failed to process {relative_path_str} after {RETRY_LIMIT} attempts")

    pbar.close()
    print(f"🎉 Completed! Processed {processed_count} files in {total_time_sec:.1f}s")

# --- RUN ---
if __name__ == "__main__":
    asyncio.run(main())