import os
import json
import time
import pickle
import traceback
import nest_asyncio
from pathlib import Path
from llama_index.readers.file import MarkdownReader
from llama_index.core.ingestion import IngestionPipeline
from llama_index.core.schema import TextNode
from tqdm.asyncio import tqdm
import hashlib
import asyncio

# LlamaIndex Components for Markdown parsing and chunking
from llama_index.core.node_parser import SimpleNodeParser

# --- LLM CONFIGURATION IMPORTS ---
from llama_index.llms.openai_like import OpenAILike
from llama_index.core import Settings

nest_asyncio.apply()

# --- PATH CONFIG ---
INPUT_DIR = Path("/home/ai-intern02/champ_RAG")
DOC_PATH = INPUT_DIR / "DOL"
PROGRESS_FILE = "/home/ai-intern02/champ_RAG/json/markdown.json"
OUTPUT_DIR = Path("/home/ai-intern02/champ_RAG/plk_markdown")
os.makedirs(OUTPUT_DIR, exist_ok=True)

RETRY_LIMIT = 10
RETRY_DELAY = 5  # seconds

# --- LOAD PROGRESS ---
if os.path.exists(PROGRESS_FILE):
    with open(PROGRESS_FILE, "r", encoding="utf-8") as f:
        completed_files = json.load(f)
else:
    completed_files = {}

# --- LLM GLOBAL SETTINGS ---
llm_instance = OpenAILike(
    model="google/gemma-3-27b-it",
    api_base="http://203.156.3.45/vllm/v1",
    api_key="xxxx",  # ← ใส่ API key ของคุณ
    temperature=0.2,
    is_function_calling_model=False,
    max_tokens=300,
)
Settings.llm = llm_instance

# --- INGESTION PIPELINE ---
simple_parser = SimpleNodeParser.from_defaults(chunk_size=20000)

pipeline = IngestionPipeline(transformations=[
    simple_parser,
])

# --- MAIN LOGIC ---
async def main():
    all_files = list(Path(DOC_PATH).rglob("*.md"))
    to_process = [f for f in all_files if str(f.relative_to(DOC_PATH)).replace("\\", "/") not in completed_files]

    if len(to_process) == 0:
        print("🎉 ไม่มีไฟล์ Markdown ที่ต้องประมวลผล")
        return

    total_time_sec = 0.0
    total_kb = 0.0
    processed_count = 0

    pbar = tqdm(to_process, desc="Processing files", unit="file")

    for idx, file_path in enumerate(pbar):
        relative_path_str = str(file_path.relative_to(DOC_PATH)).replace("\\", "/")
        file_name_only = file_path.name
        success = False
        start_time = time.time()
        file_size_kb = os.path.getsize(file_path) / 1024.0

        pbar.set_description(f"Processing: {relative_path_str[:30]}...")

        for attempt in range(RETRY_LIMIT):
            try:
                reader = MarkdownReader()
                docs = reader.load_data(file_path)

                nodes = await pipeline.arun(documents=docs, in_place=False, show_progress=False)

                processed_nodes = []
                for node in nodes:
                    if isinstance(node, TextNode):
                        node.metadata["file_path"] = f"DOL/{relative_path_str}"
                        node.metadata["file_name"] = file_name_only

                        # ✅ ดึง node_title จากบรรทัดแรก (## หัวข้อ)
                        first_line = node.text.strip().splitlines()[0].replace("หัวข้อ:", "").strip()
                        node_title = first_line if first_line else "ไม่พบหัวข้อ"

                        node.metadata["node_title"] = node_title

                        # ✅ ถ้ายังไม่มีหัวข้อในเนื้อหา ให้เติมเอง
                        if not node.text.startswith(f"หัวข้อ: {node_title}"):
                            node.text = f"หัวข้อ: {node_title}\n\n{node.text}"

                        processed_nodes.append(node)

                short_name = hashlib.sha256(relative_path_str.encode('utf-8')).hexdigest()[:16]
                output_pkl = OUTPUT_DIR / f"{short_name}.pkl"
                with open(output_pkl, "wb") as f:
                    pickle.dump(processed_nodes, f)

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
                    "nodes_count": len(processed_nodes)
                }

                with open(PROGRESS_FILE, "w", encoding="utf-8") as f:
                    json.dump(completed_files, f, indent=2, ensure_ascii=False)

                pbar.set_postfix({
                    'nodes': len(processed_nodes),
                    'size': f"{file_size_kb:.1f}KB",
                    'time': f"{duration:.1f}s"
                })

                success = True
                break

            except Exception as e:
                if attempt == RETRY_LIMIT - 1:
                    pbar.write(f"❌ Error with {relative_path_str}: {str(e)}")
                    pbar.write(f"Full traceback: {traceback.format_exc()}")
                await asyncio.sleep(RETRY_DELAY)

        if not success:
            pbar.write(f"⛔ Failed to process {relative_path_str} after {RETRY_LIMIT} attempts")

    pbar.close()
    print(f"🎉 Completed! Processed {processed_count} files in {total_time_sec:.1f}s")

# --- RUN ---
if __name__ == "__main__":
    asyncio.run(main())