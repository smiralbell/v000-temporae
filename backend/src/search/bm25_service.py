"""BM25 service for keyword-based search - Hybrid search component."""
from typing import List, Dict, Any, Optional
import re
from collections import Counter

try:
    from rank_bm25 import BM25Okapi
    HAS_BM25 = True
except ImportError:
    HAS_BM25 = False
    print("⚠️  rank-bm25 no instalado. Instala con: pip install rank-bm25")


class BM25Service:
    """BM25 service for keyword-based search."""
    
    def __init__(self):
        self.has_bm25 = HAS_BM25
        if not self.has_bm25:
            print("⚠️  BM25 no disponible, usando búsqueda por palabras clave simple")
    
    def tokenize(self, text: str) -> List[str]:
        """Tokenize text into words."""
        # Remove punctuation and split into words
        words = re.findall(r'\b\w+\b', text.lower())
        # Filter out very short words
        return [w for w in words if len(w) > 2]
    
    def search(
        self,
        query: str,
        documents: List[Dict[str, Any]],
        top_k: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Search documents using BM25.
        
        Args:
            query: Search query
            documents: List of documents with 'content' field
            top_k: Number of results to return
        
        Returns:
            List of documents with BM25 scores
        """
        if not documents:
            return []
        
        # Extract content from documents
        doc_texts = []
        doc_metadata = []
        
        for doc in documents:
            content = doc.get('content', '')
            if isinstance(content, str) and content.strip():
                doc_texts.append(content)
                doc_metadata.append(doc)
        
        if not doc_texts:
            return []
        
        if self.has_bm25:
            return self._search_with_bm25(query, doc_texts, doc_metadata, top_k)
        else:
            return self._search_simple_keyword(query, doc_texts, doc_metadata, top_k)
    
    def _search_with_bm25(
        self,
        query: str,
        doc_texts: List[str],
        doc_metadata: List[Dict[str, Any]],
        top_k: int
    ) -> List[Dict[str, Any]]:
        """Search using BM25 algorithm."""
        # Tokenize documents
        tokenized_docs = [self.tokenize(doc) for doc in doc_texts]
        
        # Create BM25 index
        bm25 = BM25Okapi(tokenized_docs)
        
        # Tokenize query
        query_tokens = self.tokenize(query)
        
        if not query_tokens:
            return []
        
        # Get BM25 scores
        scores = bm25.get_scores(query_tokens)
        
        # Combine scores (average of all query tokens)
        if len(query_tokens) > 1:
            # For multiple tokens, use average
            doc_scores = scores
        else:
            doc_scores = scores
        
        # Create results with scores
        results = []
        for i, (score, metadata) in enumerate(zip(doc_scores, doc_metadata)):
            if score > 0:  # Only include documents with positive scores
                result = metadata.copy()
                result['bm25_score'] = float(score)
                result['score'] = float(score)  # For compatibility
                results.append(result)
        
        # Sort by score descending
        results.sort(key=lambda x: x['bm25_score'], reverse=True)
        
        return results[:top_k]
    
    def _search_simple_keyword(
        self,
        query: str,
        doc_texts: List[str],
        doc_metadata: List[Dict[str, Any]],
        top_k: int
    ) -> List[Dict[str, Any]]:
        """Simple keyword search fallback when BM25 is not available."""
        query_tokens = self.tokenize(query)
        query_lower = query.lower()
        
        if not query_tokens:
            return []
        
        results = []
        for doc_text, metadata in zip(doc_texts, doc_metadata):
            doc_lower = doc_text.lower()
            
            # Count matches
            matches = sum(1 for token in query_tokens if token in doc_lower)
            
            if matches > 0:
                # Calculate simple score based on matches and frequency
                match_ratio = matches / len(query_tokens)
                frequency = sum(doc_lower.count(token) for token in query_tokens)
                
                # Simple scoring: match ratio + normalized frequency
                score = match_ratio * 0.7 + min(frequency / 10, 0.3)
                
                result = metadata.copy()
                result['bm25_score'] = score
                result['score'] = score
                result['matches'] = matches
                results.append(result)
        
        # Sort by score descending
        results.sort(key=lambda x: x['bm25_score'], reverse=True)
        
        return results[:top_k]

