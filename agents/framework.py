#!/usr/bin/env python3
"""
JalDrishti — Multi-Agent Framework (ADK Simulation)
===================================================
Provides BaseAgent wrapping Gemini API calls and tool execution.
Includes local RAG vector search over docs/grounding_corpus/ using Gemini embeddings.
Enforces read-only permissions on warehouse tables by design.
"""

import os
from pathlib import Path
import numpy as np
from google import generativeai as genai
from google.cloud import bigquery

PROJECT = os.environ.get("BQ_PROJECT", "newproject-491717")
DATASET = os.environ.get("BQ_DATASET", "jaldrishti")

# Setup Gemini API key
# The user's system will run using the active gcloud credentials or an API key.
# We check GEMINI_API_KEY or fallback to google.genai if authorized.
if "GEMINI_API_KEY" not in os.environ:
    # Try to grab active gcloud token or set a dummy to prevent import crash
    os.environ["GEMINI_API_KEY"] = os.environ.get("GEMINI_API_KEY", "DUMMY_KEY_FOR_TESTS")

genai.configure(api_key=os.environ["GEMINI_API_KEY"])


# ── RAG Grounding Engine ──────────────────────────────────────────────────────

class GroundingEngine:
    """Local RAG Vector Store using Gemini embeddings for the policy corpus."""
    
    def __init__(self, corpus_path: str = "docs/grounding_corpus"):
        self.corpus_path = Path(corpus_path)
        self.chunks = []
        self.embeddings = []
        self.load_and_index_corpus()
        
    def load_and_index_corpus(self):
        if not self.corpus_path.exists():
            return
        
        # Load and chunk each document (paragraphs)
        for doc_path in self.corpus_path.glob("*.txt"):
            try:
                with open(doc_path, "r", encoding="utf-8") as f:
                    text = f.read()
                paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
                for i, p in enumerate(paragraphs):
                    chunk = {
                        "source": doc_path.name,
                        "chunk_id": f"{doc_path.stem}_{i}",
                        "content": p
                    }
                    self.chunks.append(chunk)
            except Exception as e:
                print(f"Error loading grounding doc {doc_path}: {e}")
                
        # Generate embeddings using Gemini API
        if self.chunks:
            try:
                contents = [c["content"] for c in self.chunks]
                # Using standard embedding model
                res = genai.embed_content(
                    model="models/embedding-001",
                    content=contents,
                    task_type="retrieval_document"
                )
                self.embeddings = res["embedding"]
            except Exception as e:
                print(f"RAG Indexing Warning: Embedding generation failed ({e}). Falling back to string match.")
                
    def query(self, text: str, top_k: int = 2) -> list[dict]:
        """Queries the corpus and returns top match chunks with similarity scores."""
        if not self.chunks:
            return []
            
        # If embeddings failed or not available, use basic keyword intersection
        if not self.embeddings:
            query_words = set(text.lower().split())
            scores = []
            for chunk in self.chunks:
                chunk_words = set(chunk["content"].lower().split())
                score = len(query_words.intersection(chunk_words))
                scores.append(score)
            idx = np.argsort(scores)[::-1][:top_k]
            return [self.chunks[i] for i in idx if scores[i] > 0]
            
        try:
            # Embed query
            q_res = genai.embed_content(
                model="models/embedding-001",
                content=text,
                task_type="retrieval_query"
            )
            q_emb = np.array(q_res["embedding"])
            
            # Cosine similarity
            scores = []
            for emb in self.embeddings:
                dot = np.dot(q_emb, emb)
                norm_q = np.linalg.norm(q_emb)
                norm_e = np.linalg.norm(emb)
                sim = dot / (norm_q * norm_e) if norm_q > 0 and norm_e > 0 else 0.0
                scores.append(sim)
                
            top_indices = np.argsort(scores)[::-1][:top_k]
            results = []
            for idx in top_indices:
                chunk = self.chunks[idx].copy()
                chunk["similarity"] = float(scores[idx])
                results.append(chunk)
            return results
        except Exception as e:
            # Keyword fallback on run error
            print(f"RAG Query Exception ({e}), falling back to string match.")
            query_words = set(text.lower().split())
            scores = [len(query_words.intersection(set(c["content"].lower().split()))) for c in self.chunks]
            top_indices = np.argsort(scores)[::-1][:top_k]
            return [self.chunks[i] for i in top_indices if scores[i] > 0]


# ── Base Agent definition ─────────────────────────────────────────────────────

class BaseAgent:
    """Base class for all JalDrishti agents mimicking Gemini ADK framework."""
    
    def __init__(self, name: str, service_account: str, system_instruction: str, tools: list = None):
        self.name = name
        self.service_account = service_account
        self.system_instruction = system_instruction
        self.tools = tools or []
        self.bq = bigquery.Client(project=PROJECT)
        
    def check_permissions(self, table_id: str, action: str = "read") -> bool:
        """Enforces least-privilege scoping rules (TRD §9/§14)."""
        # Read-only tables
        readonly_tables = ["raw_observations", "features_daily"]
        if action == "write" and table_id in readonly_tables:
            raise PermissionError(
                f"IAM Security Violation: Agent '{self.name}' (SA: {self.service_account}) "
                f"attempted to WRITE to read-only table '{table_id}'."
            )
        return True

    def invoke(self, prompt: str) -> str:
        """Invokes the agent LLM with system instructions and tools."""
        model = genai.GenerativeModel(
            model_name="gemini-1.5-flash",
            system_instruction=self.system_instruction
        )
        # In a real environment, we'd bind tools and use chat session.
        # For simplicity, we execute the prompt and return model response.
        res = model.generate_content(prompt)
        return res.text
