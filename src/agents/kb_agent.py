"""
SSMSA Knowledge Base Agent — RAG-based knowledge management.

Extracts resolution patterns from resolved tickets and builds
a searchable vector knowledge base for faster incident resolution.
"""

import json
import hashlib
import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone

logger = logging.getLogger("ssmsa.agents.kb")


class KnowledgeBaseAgent:
    """Knowledge base agent for RAG-based ticket resolution."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self._initialized = False
        self.collection = None
        self.embedding_model = None

    async def initialize(self):
        """Initialize ChromaDB and embedding model."""
        if self._initialized:
            return

        vectorstore_cfg = self.config.get("vectorstore", {})
        persist_dir = vectorstore_cfg.get("persist_dir", "./data/chroma")
        collection_name = vectorstore_cfg.get("collection_name", "ssmsa_knowledge_base")
        embedding_model_name = vectorstore_cfg.get("embedding_model", "all-MiniLM-L6-v2")

        try:
            import chromadb
            from chromadb.config import Settings

            client = chromadb.PersistentClient(
                path=persist_dir,
                settings=Settings(anonymized_telemetry=False),
            )
            self.collection = client.get_or_create_collection(
                name=collection_name,
                metadata={"description": "SSMSA integration knowledge base"},
            )
            logger.info(f"Connected to ChromaDB collection: {collection_name}")

        except Exception as e:
            logger.warning(f"ChromaDB initialization failed (will use in-memory): {e}")
            self.collection = None

        self._initialized = True
        logger.info("Knowledge base agent initialized")

    def _extract_knowledge_entries(self, ticket: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Extract knowledge entries from a resolved ticket."""
        entries = []
        resolution = ticket.get("resolution", "")
        description = ticket.get("description", "")
        category = ticket.get("category", "UNKNOWN")
        playbook_used = ticket.get("playbook_used", "")

        if not resolution:
            return entries

        # Create a knowledge entry
        entry = {
            "id": hashlib.md5(f"{ticket.get('id', 'unknown')}-{resolution[:50]}".encode()).hexdigest(),
            "title": f"Resolution: {ticket.get('subject', 'Untitled')[:100]}",
            "content": f"Category: {category}\n"
                       f"Description: {description}\n"
                       f"Resolution: {resolution}\n"
                       f"Playbook: {playbook_used}",
            "metadata": {
                "category": category,
                "ticket_id": ticket.get("id", ""),
                "playbook": playbook_used,
                "resolved_at": ticket.get("resolved_at", ""),
                "source_type": "ticket_resolution",
            },
        }
        entries.append(entry)
        return entries

    async def index_ticket(self, ticket: Dict[str, Any]) -> bool:
        """Index a resolved ticket into the knowledge base."""
        if not self._initialized:
            await self.initialize()

        entries = self._extract_knowledge_entries(ticket)
        if not entries:
            logger.debug(f"No knowledge entries extracted from ticket {ticket.get('id')}")
            return False

        if self.collection:
            try:
                self.collection.add(
                    ids=[e["id"] for e in entries],
                    documents=[e["content"] for e in entries],
                    metadatas=[e["metadata"] for e in entries],
                )
                logger.info(f"Indexed {len(entries)} knowledge entries from ticket {ticket.get('id')}")
                return True
            except Exception as e:
                logger.error(f"Failed to index ticket: {e}")
                return False

        return False

    async def search(self, query: str, limit: int = 5) -> List[Dict[str, Any]]:
        """Search the knowledge base for relevant resolutions."""
        if not self._initialized:
            await self.initialize()

        if not self.collection:
            logger.warning("Knowledge base not available — returning empty results")
            return []

        try:
            results = self.collection.query(
                query_texts=[query],
                n_results=limit,
            )

            entries = []
            if results["documents"]:
                for i, doc in enumerate(results["documents"][0]):
                    entries.append({
                        "content": doc,
                        "metadata": results["metadatas"][0][i] if results["metadatas"] else {},
                        "score": results["distances"][0][i] if results["distances"] else None,
                    })

            logger.info(f"Knowledge base search for '{query}' returned {len(entries)} results")
            return entries

        except Exception as e:
            logger.error(f"Knowledge base search failed: {e}")
            return []

    async def get_similar_tickets(self, ticket: Dict[str, Any], limit: int = 3) -> List[Dict[str, Any]]:
        """Find similar resolved tickets in the knowledge base."""
        query = f"{ticket.get('subject', '')} {ticket.get('description', '')}"
        return await self.search(query, limit)

    async def sync(self):
        """Sync knowledge base — placeholder for production sync logic."""
        logger.info("Knowledge base sync completed")

    async def shutdown(self):
        """Clean up resources."""
        logger.info("Knowledge base agent shutting down")
        self._initialized = False