# indexing_scripts/status_sync_manager.py (Final Correct Version with Enhanced Logging and Verification)

import sys
import os
import logging
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent.parent))

import psycopg2
import qdrant_client
from qdrant_client.http import models as rest
from tqdm import tqdm

# --- Logging Configuration ---
# Set up a more detailed logger specifically for this script
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - [SYNC_SCRIPT] - %(message)s')
logger = logging.getLogger(__name__)

# --- Database and Qdrant Configuration ---
DB_NAME = "dol_project_db"
DB_USER = "postgres"
DB_PASS = "orion23"
DB_HOST = "localhost"
DB_PORT = "5435"
QDRANT_URL = "http://localhost:6337"
QDRANT_COLLECTION = "dol_project_qdrant_db"

def sync_statuses_to_qdrant():
    """
    Connects to PostgreSQL to get the latest status for each knowledge item,
    then connects to Qdrant to update the status payload for all associated points.
    This version includes detailed logging and immediate verification for debugging.
    """
    logger.info("--- 🟢 Starting Qdrant Status Sync Process (Safe Set Payload Mode) ---")

    try:
        # Establish connections to both services
        conn = psycopg2.connect(dbname=DB_NAME, user=DB_USER, password=DB_PASS, host=DB_HOST, port=DB_PORT)
        qdrant = qdrant_client.QdrantClient(url=QDRANT_URL)
        logger.info("✅ Successfully connected to PostgreSQL and Qdrant.")
    except Exception as e:
        logger.error(f"❌ Failed to connect to required services: {e}")
        return

    try:
        with conn.cursor() as cur:
            # Fetch all items and their current status from the master database (PostgreSQL)
            cur.execute("SELECT id, status FROM knowledge_items")
            all_items = cur.fetchall()

            if not all_items:
                logger.info("No items found in the PostgreSQL 'knowledge_items' table to sync. Exiting.")
                return

            logger.info(f"Found {len(all_items)} total items in PostgreSQL. Checking and updating their statuses in Qdrant...")
            total_points_updated = 0

            for item_id, status in tqdm(all_items, desc="Syncing statuses to Qdrant"):
                try:
                    logger.info(f"Processing item_id: {item_id} from PostgreSQL, required status is '{status}'.")

                    # Find all points in Qdrant that belong to the current item_id
                    scrolled_points, _ = qdrant.scroll(
                        collection_name=QDRANT_COLLECTION,
                        scroll_filter=rest.Filter(must=[rest.FieldCondition(key="item_id", match=rest.MatchValue(value=item_id))]),
                        limit=10000,
                        with_payload=["status"],
                        with_vectors=False
                    )

                    if not scrolled_points:
                        logger.warning(f"⚠️ No points found in Qdrant for item_id: {item_id}. This item might be new or there's an indexing issue.")
                        continue

                    points_to_update = [point.id for point in scrolled_points if point.payload.get("status") != status]

                    if not points_to_update:
                        logger.info(f"Status for all points of item_id: {item_id} is already '{status}' in Qdrant. Skipping update.")
                        continue

                    logger.info(f"Found {len(points_to_update)} points for item_id={item_id} that require a status update to '{status}'.")

                    # Perform the payload update for the filtered points
                    update_result = qdrant.set_payload(
                        collection_name=QDRANT_COLLECTION,
                        payload={"status": status},
                        points=points_to_update,
                        wait=True
                    )

                    if update_result.status == rest.UpdateStatus.COMPLETED:
                        total_points_updated += len(points_to_update)
                        logger.info(f"✅ Successfully sent update command for {len(points_to_update)} points of item_id={item_id}.")

                        # ================================================================
                        # ▼▼▼ โค้ดส่วนตรวจสอบการอัปเดต (DEBUGGING BLOCK) ▼▼▼
                        # ================================================================
                        if points_to_update:
                            logger.info(f"--- DEBUG: Verifying payload for points of item_id={item_id} ---")
                            # ดึงข้อมูลที่เพิ่งอัปเดตกลับมาดูทันที
                            retrieved_points = qdrant.retrieve(
                                collection_name=QDRANT_COLLECTION,
                                ids=points_to_update,
                                with_payload=True,
                                with_vectors=False
                            )
                            # แสดงสถานะของแต่ละ Point ใน Log
                            for point in retrieved_points:
                                logger.info(f"--- DEBUG: Point ID {point.id}, Actual Payload Status in Qdrant: '{point.payload.get('status')}' ---")
                        # ================================================================
                        # ▲▲▲ สิ้นสุดโค้ดส่วนตรวจสอบ ▲▲▲
                        # ================================================================

                    else:
                        logger.error(f"❌ Failed to update status for item_id={item_id}. Qdrant response: {update_result.status}")

                except Exception as e:
                    logger.error(f"An error occurred while syncing status for item_id {item_id}: {e}", exc_info=True)

            logger.info(f"🎉 Sync process complete. Total points updated in Qdrant: {total_points_updated}")

    except Exception as e:
        logger.error(f"❌ A critical error occurred during the main sync process: {e}", exc_info=True)
    finally:
        # Always close the database connection
        if conn:
            conn.close()
            logger.info("PostgreSQL connection closed.")

if __name__ == "__main__":
    sync_statuses_to_qdrant()