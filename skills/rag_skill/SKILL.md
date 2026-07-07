---
name: RAG Retrieval Skill
description: Capability to retrieve targeted, clinical evidence from local markdown databases using SentenceTransformer embeddings. Used by RAGAgent.
---

# RAG Retrieval Skill

This skill guides the semantic query building and cosine similarity matching process. It targets the local knowledge base to fetch evidence-based clinical protocols.

## Core Directives
1. **Query Construction**: Formulate semantic queries combining check-in details (emotion, trigger context, activity, program phase).
2. **MiniLM Embeddings**: Convert queries and markdown chunks to 384-dimensional dense vectors.
3. **Similarity Thresholding**: Retrieve top 2 sections. Map results to metadata (e.g. stress coping for anxious states).
