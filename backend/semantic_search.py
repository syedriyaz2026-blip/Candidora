"""Semantic job search using sentence transformers for vector embeddings."""

import json
import logging
import pickle
from pathlib import Path
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
import numpy as np

from backend import models as m
from backend.db import SessionLocal

logger = logging.getLogger(__name__)

# Model configuration
EMBEDDING_MODEL = "all-MiniLM-L6-v2"  # Fast, good quality, 384 dimensions
EMBEDDING_DIM = 384
CACHE_DIR = Path(".cache/embeddings")
CACHE_DIR.mkdir(parents=True, exist_ok=True)

# Global model instance (lazy loaded)
_embedding_model = None
_job_embeddings_cache: Dict[str, np.ndarray] = {}
_resume_embeddings_cache: Dict[str, np.ndarray] = {}


def get_embedding_model():
    """Lazy load the sentence transformer model."""
    global _embedding_model
    if _embedding_model is None:
        from sentence_transformers import SentenceTransformer
        logger.info(f"Loading embedding model: {EMBEDDING_MODEL}")
        _embedding_model = SentenceTransformer(EMBEDDING_MODEL)
    return _embedding_model


def get_job_text(job: m.Job) -> str:
    """Extract searchable text from a job."""
    parts = [
        job.title,
        job.company,
        job.location,
        job.description,
        job.responsibilities or "",
        getattr(job, "required_qualifications", "") or "",
        " ".join(getattr(job, "skills", []) or []),
        " ".join(getattr(job, "mandatory_skills", []) or []),
        " ".join(getattr(job, "preferred_skills", []) or []),
        getattr(job, "education", "") or "",
    ]
    details = job.details or {}
    if details.get("work_mode"):
        parts.append(details["work_mode"])
    if details.get("employment_type"):
        parts.append(details["employment_type"])
    return " ".join(filter(None, parts))


def get_resume_text(resume: m.Resume) -> str:
    """Extract searchable text from a resume."""
    parsed = resume.parsed or {}
    parts = [
        parsed.get("name", ""),
        parsed.get("summary", ""),
        " ".join(parsed.get("skills", []) or []),
        " ".join(parsed.get("tools", []) or []),
        " ".join(parsed.get("experience", []) or []),
        " ".join(parsed.get("education", []) or []),
        " ".join(parsed.get("certifications", []) or []),
        " ".join(parsed.get("projects", []) or []),
    ]
    return " ".join(filter(None, parts))


def encode_text(text: str) -> np.ndarray:
    """Generate embedding for text."""
    model = get_embedding_model()
    # Truncate if too long (model max length is typically 512 tokens)
    text = text[:8000]  # Rough character limit
    embedding = model.encode(text, convert_to_numpy=True, normalize_embeddings=True)
    return embedding.astype(np.float32)


def get_job_embedding(job: m.Job, force_refresh: bool = False) -> np.ndarray:
    """Get or compute job embedding with caching."""
    cache_key = f"job_{job.id}"
    
    if not force_refresh and cache_key in _job_embeddings_cache:
        return _job_embeddings_cache[cache_key]
    
    # Check disk cache
    cache_file = CACHE_DIR / f"{cache_key}.npy"
    if not force_refresh and cache_file.exists():
        try:
            embedding = np.load(cache_file)
            _job_embeddings_cache[cache_key] = embedding
            return embedding
        except Exception:
            pass
    
    # Compute embedding
    text = get_job_text(job)
    embedding = encode_text(text)
    
    # Cache in memory and disk
    _job_embeddings_cache[cache_key] = embedding
    try:
        np.save(cache_file, embedding)
    except Exception:
        pass
    
    return embedding


def get_resume_embedding(resume: m.Resume, force_refresh: bool = False) -> np.ndarray:
    """Get or compute resume embedding with caching."""
    cache_key = f"resume_{resume.id}"
    
    if not force_refresh and cache_key in _resume_embeddings_cache:
        return _resume_embeddings_cache[cache_key]
    
    # Check disk cache
    cache_file = CACHE_DIR / f"{cache_key}.npy"
    if not force_refresh and cache_file.exists():
        try:
            embedding = np.load(cache_file)
            _resume_embeddings_cache[cache_key] = embedding
            return embedding
        except Exception:
            pass
    
    # Compute embedding
    text = get_resume_text(resume)
    embedding = encode_text(text)
    
    # Cache in memory and disk
    _resume_embeddings_cache[cache_key] = embedding
    try:
        np.save(CACHE_DIR / f"resume_{resume.id}.npy", embedding)
    except Exception:
        pass
    
    return embedding


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Compute cosine similarity between two vectors."""
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))


def semantic_search_jobs(
    query: str,
    user_id: str,
    limit: int = 20,
    threshold: float = 0.3
) -> List[Dict[str, Any]]:
    """
    Perform semantic search for jobs matching the query.
    
    Args:
        query: Search query text
        user_id: User ID for filtering
        limit: Maximum results to return
        threshold: Minimum similarity threshold (0-1)
    
    Returns:
        List of job matches with similarity scores
    """
    with SessionLocal() as db:
        # Get query embedding
        query_embedding = encode_text(query)
        
        # Get all jobs for the user (owned + published agency jobs)
        jobs = db.query(m.Job).filter(
            (m.Job.user_id == user_id) |
            ((m.Job.posting_type == "AGENCY") & 
             (m.Job.lifecycle_status == "PUBLISHED") & 
             (m.Job.approval_status == "APPROVED"))
        ).all()
        
        if not jobs:
            return []
        
        # Get embeddings for all jobs
        job_embeddings = []
        for job in jobs:
            try:
                emb = get_job_embedding(job)
                job_embeddings.append((job, emb))
            except Exception as e:
                logger.warning(f"Failed to embed job {job.id}: {e}")
        
        if not job_embeddings:
            return []
        
        # Compute similarities
        query_emb = encode_text(query)
        results = []
        for job, emb in job_embeddings:
            sim = cosine_similarity(query_emb, emb)
            if sim >= threshold:
                results.append({
                    "job_id": job.id,
                    "title": job.title,
                    "company": job.company,
                    "location": job.location,
                    "similarity": round(sim * 100, 1),
                    "description_preview": job.description[:200] + "..." if len(job.description) > 200 else job.description,
                })
        
        # Sort by similarity descending
        results.sort(key=lambda x: x["similarity"], reverse=True)
        return results[:limit]


def semantic_job_recommendations(
    user_id: str,
    limit: int = 10,
    threshold: float = 0.4
) -> List[Dict[str, Any]]:
    """
    Get semantic job recommendations based on user's resume and profile.
    """
    with SessionLocal() as db:
        # Get user's default resume
        resume = db.query(m.Resume).filter(
            m.Resume.user_id == user_id,
            m.Resume.is_default == True,
            m.Resume.deleted_at.is_(None)
        ).first()
        
        if not resume:
            return []
        
        # Get user profile
        profile = db.query(m.Profile).filter(m.Profile.user_id == user_id).first()
        
        # Create user profile text
        resume_text = get_resume_text(resume)
        profile_obj = db.query(m.Profile).filter(m.Profile.user_id == user_id).first()
        profile_text = ""
        if profile_obj and profile_obj.data:
            profile_text = " ".join([
                profile_obj.data.get("summary", "") or "",
                " ".join(profile_obj.data.get("skills", []) or []),
                profile_obj.data.get("experience", "") or "",
            ])
        
        user_text = f"{resume_text} {profile_text}".strip()
        if not user_text:
            return []
        
        # Get user embedding
        user_embedding = encode_text(user_text)
        
        # Get all relevant jobs
        jobs = db.query(m.Job).filter(
            (m.Job.user_id == user_id) |
            ((m.Job.posting_type == "AGENCY") & 
             (m.Job.lifecycle_status == "PUBLISHED") & 
             (m.Job.approval_status == "APPROVED"))
        ).all()
        
        if not jobs:
            return []
        
        # Compute similarities
        user_emb = encode_text(user_text)
        results = []
        
        for job in jobs:
            try:
                job_emb = get_job_embedding(job)
                sim = cosine_similarity(user_emb, job_emb)
                if sim >= 0.4:  # Higher threshold for recommendations
                    results.append({
                        "job_id": job.id,
                        "title": job.title,
                        "company": job.company,
                        "location": job.location,
                        "similarity": round(sim * 100, 1),
                        "match_reasons": get_match_reasons(job, threshold=0.5),
                    })
            except Exception as e:
                logger.warning(f"Failed to compute similarity for job {job.id}: {e}")
        
        results.sort(key=lambda x: x["similarity"], reverse=True)
        return results[:limit]


def get_match_reasons(job: m.Job, threshold: float = 0.5) -> List[str]:
    """Get human-readable reasons why a job matches."""
    reasons = []
    # This would use the existing matching engine for detailed reasons
    # For now, return basic info
    if job.skills:
        return [f"Requires: {', '.join(job.skills[:5])}"]
    return []


def setup_semantic_api_routes():
    """Add semantic search routes to the FastAPI app."""
    from fastapi import APIRouter, Depends, HTTPException
    from backend.security import current_user, company_user
    from backend.db import get_db
    from backend import models as m
    
    router = APIRouter(prefix="/api/semantic", tags=["Semantic Search"])
    
    @router.post("/search", response_model=List[Dict])
    def semantic_search(
        request: Dict,
        user=Depends(company_user),
        db=Depends(get_db)
    ):
        """Semantic search for jobs."""
        query = request.get("query", "")
        limit = request.get("limit", 20)
        threshold = request.get("threshold", 0.3)
        
        if not query.strip():
            raise HTTPException(400, "Query cannot be empty")
        
        results = semantic_search_jobs(query, user.id, limit, threshold)
        return results
    
    @router.get("/recommendations", response_model=List[Dict])
    def get_recommendations(
        limit: int = 10,
        threshold: float = 0.4,
        user=Depends(company_user),
        db=Depends(get_db)
    ):
        """Get semantic job recommendations based on user's profile."""
        results = semantic_job_recommendations(user.id, limit, threshold)
        return results
    
    return router