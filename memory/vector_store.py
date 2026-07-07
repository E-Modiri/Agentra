import os
import re
import pickle
import numpy as np
from sentence_transformers import SentenceTransformer

# Paths
KB_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'knowledge_base')
INDEX_PATH = os.path.join(os.path.dirname(__file__), 'vector_store.pkl')

class VectorStore:
    def __init__(self, model_name='all-MiniLM-L6-v2'):
        self.model = SentenceTransformer(model_name)
        self.chunks = []
        self.embeddings = None
        
        # Load index or build it
        if os.path.exists(INDEX_PATH):
            self.load_index()
        else:
            self.build_index()

    def parse_markdown_files(self):
        chunks = []
        for filename in os.listdir(KB_DIR):
            if not filename.endswith('.md'):
                continue
            
            filepath = os.path.join(KB_DIR, filename)
            with open(filepath, 'r', encoding='utf-8') as f:
                content = f.read()
                
            # Split sections by heading level 2 (##) or level 3 (###)
            # Find all matches of sections
            # We look for a heading, optional subheadings, then content until the next heading or end
            sections = re.split(r'\n(##+\s+)', content)
            
            # Reconstruct sections
            header = sections[0] # general file intro
            current_tag = ""
            
            i = 1
            while i < len(sections):
                marker = sections[i]
                body = sections[i+1] if i+1 < len(sections) else ""
                
                # Split body into title (first line) and content
                lines = body.split('\n')
                section_title = lines[0].strip()
                section_content = '\n'.join(lines[1:]).strip()
                
                # Extract tags if present
                tags = []
                tags_match = re.search(r'Tags:\s*(.*)', section_content, re.IGNORECASE)
                if tags_match:
                    tags = [t.strip().lower() for t in tags_match.group(1).split(',')]
                    # Strip tags line from content
                    section_content = re.sub(r'Tags:\s*.*', '', section_content, flags=re.IGNORECASE).strip()
                
                chunks.append({
                    "file": filename,
                    "title": section_title,
                    "content": section_content,
                    "tags": tags
                })
                i += 2
        return chunks

    def build_index(self):
        print("Parsing markdown files from knowledge base...")
        self.chunks = self.parse_markdown_files()
        if not self.chunks:
            print("No knowledge base chunks found.")
            return
            
        print(f"Generating embeddings for {len(self.chunks)} chunks...")
        # Prepare text representation for embedding (combine title and content)
        texts = [f"{c['title']}\n{c['content']}" for c in self.chunks]
        self.embeddings = self.model.encode(texts, show_progress_bar=False)
        
        # Save to cache
        self.save_index()

    def save_index(self):
        with open(INDEX_PATH, 'wb') as f:
            pickle.dump((self.chunks, self.embeddings), f)
        print("Vector store saved to cache.")

    def load_index(self):
        with open(INDEX_PATH, 'rb') as f:
            self.chunks, self.embeddings = pickle.load(f)
        print(f"Vector store loaded from cache ({len(self.chunks)} chunks).")

    def search(self, query, filter_tags=None, limit=2):
        if not self.chunks or self.embeddings is None:
            return []
            
        # Encode query
        query_emb = self.model.encode([query])[0]
        
        # Calculate cosine similarities
        norms = np.linalg.norm(self.embeddings, axis=1)
        query_norm = np.linalg.norm(query_emb)
        if query_norm == 0:
            similarities = np.zeros(len(self.chunks))
        else:
            similarities = np.dot(self.embeddings, query_emb) / (norms * query_norm + 1e-8)
            
        # Sort indices
        sorted_indices = np.argsort(similarities)[::-1]
        
        results = []
        for idx in sorted_indices:
            chunk = self.chunks[idx]
            score = float(similarities[idx])
            
            # Apply tag filtering if specified
            if filter_tags:
                # check if there's any intersection between filter_tags and chunk['tags']
                # filter_tags should be list of lower-case strings
                chunk_tags = set(chunk['tags'])
                match = any(tag in chunk_tags for tag in filter_tags)
                if not match:
                    continue
                    
            results.append({
                "file": chunk["file"],
                "title": chunk["title"],
                "content": chunk["content"],
                "tags": chunk["tags"],
                "score": score
            })
            
            if len(results) >= limit:
                break
                
        return results

# Singleton instance
_store = None

def get_vector_store():
    global _store
    if _store is None:
        _store = VectorStore()
    return _store

def search_knowledge_base(query, filter_tags=None, limit=2):
    store = get_vector_store()
    return store.search(query, filter_tags=filter_tags, limit=limit)

# Run direct indexing if executed
if __name__ == "__main__":
    store = get_vector_store()
    print("Test Search:")
    res = store.search("urge surfing when cravings trigger stress", limit=1)
    for r in res:
        print(f"Title: {r['title']} (File: {r['file']}, Score: {r['score']:.4f})")
        print("Content:", r['content'][:200])
