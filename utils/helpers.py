import pandas as pd
from typing import Dict, Any, List
from config import settings
from utils.logging_config import logger

def load_all_faqs() -> pd.DataFrame:
    """Loads and concatenates all FAQ CSV files from the specified folder."""
<<<<<<< HEAD
    # logger.info(f"Loading all FAQ files from: {settings.CSV_FOLDER_PATH}")
=======
    logger.info(f"Loading all FAQ files from: {settings.CSV_FOLDER_PATH}")
>>>>>>> origin/main
    all_dfs = []
    for csv_file in sorted(settings.CSV_FOLDER_PATH.glob("*.csv")):
        try:
            df = pd.read_csv(csv_file)
            all_dfs.append(df)
<<<<<<< HEAD
            # logger.info(f" -> Successfully loaded '{csv_file.name}' ({len(df)} rows)")
        except Exception as e:
            # logger.error(f" -> Failed to load '{csv_file.name}': {e}")
            pass

    if not all_dfs:
        # logger.warning("No CSV files found in the specified folder, creating an empty DataFrame.")
=======
            logger.info(f" -> Successfully loaded '{csv_file.name}' ({len(df)} rows)")
        except Exception as e:
            logger.error(f" -> Failed to load '{csv_file.name}': {e}")

    if not all_dfs:
        logger.warning("No CSV files found in the specified folder, creating an empty DataFrame.")
>>>>>>> origin/main
        return pd.DataFrame()

    faq_df = pd.concat(all_dfs, ignore_index=True)
    if "id" in faq_df.columns:
        faq_df["id"] = faq_df["id"].astype(str)
<<<<<<< HEAD
        # logger.info(f"Successfully concatenated all FAQ files. Total rows: {len(faq_df)}")
    else:
        # logger.error("Column 'id' not found in concatenated CSVs. The lookup_answer function might fail.")
=======
        logger.info(f"Successfully concatenated all FAQ files. Total rows: {len(faq_df)}")
    else:
        logger.error("Column 'id' not found in concatenated CSVs. The lookup_answer function might fail.")
>>>>>>> origin/main
        return pd.DataFrame() # Return empty df to prevent errors
    return faq_df

FAQ_DF = load_all_faqs()

def lookup_answer(ans_id: str) -> str:
    """Looks up an answer in the FAQ DataFrame by its ID."""
    if FAQ_DF.empty:
        return "FAQ database is not available."
    try:
        return FAQ_DF.loc[FAQ_DF["id"] == ans_id, "answer"].values[0]
    except IndexError:
        return "Answer not found for the given FAQ ID."
    except Exception as e:
<<<<<<< HEAD
        # logger.error(f"Error looking up FAQ answer for ID {ans_id}: {e}")
=======
        logger.error(f"Error looking up FAQ answer for ID {ans_id}: {e}")
>>>>>>> origin/main
        return "Could not retrieve answer from FAQ database."


def format_reference(node_metadata: Dict[str, Any]) -> str:
    """Creates a reference string by checking the node type."""
    doc_type = node_metadata.get('type', 'Unknown')
    
    if doc_type == "QA":
        title = node_metadata.get('node_title', 'No Title')
        file_path = node_metadata.get('file_path', 'N/A')
        page_number = node_metadata.get('page_number', 'N/A')
        
        page_str = f" Page Number: {page_number}" if page_number and page_number != 'N/A' else ""
        return f"{title} ({file_path}{page_str})"
        
    elif doc_type == "FAQ":
        ans_id = node_metadata.get('ans_id', 'N/A')
        faq_title = node_metadata.get('faq_title')
        
        if faq_title:
            return f"{faq_title} (FAQ ID: {ans_id})"
        else:
            return f"FAQ Database (FAQ ID: {ans_id})"
        
    else:
        title = node_metadata.get('node_title', 'No Title')
        file_path = node_metadata.get('file_path', 'N/A')
        return f"{title} ({file_path})"

def check_semantic_ambiguity(reranked_nodes: list, threshold: int = 3) -> List[str] | None:
    """Checks if the retrieved nodes come from a diverse set of source titles."""
    if not reranked_nodes:
        return None
    unique_titles = {node.metadata.get("node_title") for node in reranked_nodes if node.metadata.get("node_title")}
    if len(unique_titles) >= threshold:
<<<<<<< HEAD
        # logger.info(f"High title diversity detected ({len(unique_titles)} >= {threshold}). Triggering ambiguity clarification.")
        return sorted(list(unique_titles))
    
    # logger.info(f"Low title diversity ({len(unique_titles)} < {threshold}). Not ambiguous.")
=======
        logger.info(f"High title diversity detected ({len(unique_titles)} >= {threshold}). Triggering ambiguity clarification.")
        return sorted(list(unique_titles))
    
    logger.info(f"Low title diversity ({len(unique_titles)} < {threshold}). Not ambiguous.")
>>>>>>> origin/main
    return None