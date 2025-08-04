# indexing_scripts/status_sync_manager.py (Final Correct Version)

import sys
import os
import logging
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent.parent))

import psycopg2
import qdrant_client
from qdrant_client.http import models as rest
from tqdm import tqdm

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - [SYNC_SCRIPT] - %(message)s')
logger = logging.getLogger(__name__)

DB_NAME = "dol_project_db"
DB_USER = "postgres"
DB_PASS = "orion23"
DB_HOST = "localhost"
DB_PORT = "5435"
QDRANT_URL = "http://localhost:6337"
QDRANT_COLLECTION = "dol_project_qdrant_db"

def sync_statuses_to_qdrant():
    logger.info("--- 🟢 Starting Qdrant Status Sync Process (Safe Set Payload Mode) ---")
    
    try:
        conn = psycopg2.connect(dbname=DB_NAME, user=DB_USER, password=DB_PASS, host=DB_HOST, port=DB_PORT)
        qdrant = qdrant_client.QdrantClient(url=QDRANT_URL)
        logger.info("✅ Connected to PostgreSQL and Qdrant.")
    except Exception as e:
        logger.error(f"❌ Failed to connect to services: {e}"); return

    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id, status FROM knowledge_items")
            all_items = cur.fetchall()
            if not all_items:
                logger.info("No items in PostgreSQL to sync."); return

            logger.info(f"Found {len(all_items)} items. Checking and updating statuses in Qdrant...")
            total_points_updated = 0
            for item_id, status in tqdm(all_items, desc="Syncing statuses"):
                try:
                    scrolled_points, _ = qdrant.scroll(
                        collection_name=QDRANT_COLLECTION,
                        scroll_filter=rest.Filter(must=[rest.FieldCondition(key="item_id", match=rest.MatchValue(value=item_id))]),
                        limit=10000, with_payload=["status"], with_vectors=False
                    )
                    
                    points_to_update = [point.id for point in scrolled_points if point.payload.get("status") != status]
                    if not points_to_update: continue

                    logger.info(f"Found {len(points_to_update)} points for item_id={item_id} that need status update to '{status}'.")

                    update_result = qdrant.set_payload(
                        collection_name=QDRANT_COLLECTION,
                        payload={"status": status},
                        points=points_to_update,
                        wait=True
                    )
                    
                    if update_result.status == rest.UpdateStatus.COMPLETED:
                        total_points_updated += len(points_to_update)
                        logger.info(f"Successfully updated status for item_id={item_id}.")
                    else:
                        logger.error(f"Failed to update status for item_id={item_id}. Qdrant response: {update_result.status}")
                except Exception as e:
                    logger.error(f"Failed to sync status for item_id {item_id}: {e}")
            logger.info(f"✅ Sync complete. Total points updated: {total_points_updated}")
    except Exception as e:
        logger.error(f"❌ An error occurred during the sync process: {e}")
    finally:
        if conn: conn.close()

if __name__ == "__main__":
    sync_statuses_to_qdrant()