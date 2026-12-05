"""
NeuralHire — Company Service
CRUD and aggregation operations for the companies & interviewees collections.
"""
from datetime import datetime
from bson import ObjectId
from ..database import get_db


# Lean fields for dashboard tables (skip emotion/voice timelines / big reports)
_LIST_PROJECT = {
    "_id": 1,
    "name": 1,
    "email": 1,
    "status": 1,
    "ai_score": 1,
    "voice_score": 1,
    "emotion_dominant": 1,
    "created_at": 1,
    "updated_at": 1,
    "scheduled_at": 1,
    "started_at": 1,
    "completed_at": 1,
    "additional_info": 1,
    "interview_link": 1,
    "source": 1,
    "form_id": 1,
    "form_title": 1,
    # Keep scores for table + open report without a second round-trip
    "score_report": 1,
    "face_match": 1,
    "photo_path": 1,
    "proctoring": 1,
}


def _latest_per_candidate_pipeline(company_id: str, project: dict | None = None) -> list:
    """
    Collapse multiple rows per candidate into latest one.
    Candidate identity key: email (fallback to _id when email missing).
    """
    pipeline: list = [
        {"$match": {"company_id": company_id}},
    ]
    if project:
        pipeline.append({"$project": project})
    pipeline.extend(
        [
            {"$sort": {"created_at": -1}},
            {
                "$group": {
                    "_id": {"$ifNull": ["$email", {"$toString": "$_id"}]},
                    "doc": {"$first": "$$ROOT"},
                }
            },
            {"$replaceRoot": {"newRoot": "$doc"}},
        ]
    )
    return pipeline


async def get_company_by_id(company_id: str) -> dict | None:
    db = get_db()
    return await db.companies.find_one({"_id": ObjectId(company_id)})


async def get_company_by_email(email: str) -> dict | None:
    db = get_db()
    return await db.companies.find_one({"email": email})


async def update_company(company_id: str, fields: dict) -> bool:
    """Update arbitrary fields on a company document."""
    db = get_db()
    fields["updated_at"] = datetime.utcnow()
    result = await db.companies.update_one(
        {"_id": ObjectId(company_id)},
        {"$set": fields},
    )
    return result.matched_count > 0


async def get_dashboard_stats(company_id: str) -> dict:
    """
    Aggregate stats without loading full interviewee documents.
    """
    db = get_db()
    pipeline = [
        {"$match": {"company_id": company_id}},
        {"$project": {"email": 1, "status": 1, "ai_score": 1, "created_at": 1}},
        {"$sort": {"created_at": -1}},
        {
            "$group": {
                "_id": {"$ifNull": ["$email", {"$toString": "$_id"}]},
                "status": {"$first": "$status"},
                "ai_score": {"$first": "$ai_score"},
            }
        },
        {
            "$group": {
                "_id": None,
                "total": {"$sum": 1},
                "completed": {
                    "$sum": {"$cond": [{"$eq": ["$status", "completed"]}, 1, 0]}
                },
                "in_progress": {
                    "$sum": {"$cond": [{"$eq": ["$status", "in_progress"]}, 1, 0]}
                },
                "queued": {
                    "$sum": {"$cond": [{"$eq": ["$status", "queued"]}, 1, 0]}
                },
                "scheduled": {
                    "$sum": {"$cond": [{"$eq": ["$status", "scheduled"]}, 1, 0]}
                },
                "score_sum": {
                    "$sum": {
                        "$cond": [
                            {
                                "$and": [
                                    {"$eq": ["$status", "completed"]},
                                    {"$ne": ["$ai_score", None]},
                                ]
                            },
                            "$ai_score",
                            0,
                        ]
                    }
                },
                "score_n": {
                    "$sum": {
                        "$cond": [
                            {
                                "$and": [
                                    {"$eq": ["$status", "completed"]},
                                    {"$ne": ["$ai_score", None]},
                                ]
                            },
                            1,
                            0,
                        ]
                    }
                },
            }
        },
    ]
    rows = await db.interviewees.aggregate(pipeline).to_list(1)
    if not rows:
        return {
            "total_applicants": 0,
            "completed": 0,
            "in_progress": 0,
            "queued": 0,
            "scheduled": 0,
            "avg_score": None,
        }
    r = rows[0]
    score_n = int(r.get("score_n") or 0)
    avg_score = round(float(r["score_sum"]) / score_n, 1) if score_n else None
    return {
        "total_applicants": int(r.get("total") or 0),
        "completed": int(r.get("completed") or 0),
        "in_progress": int(r.get("in_progress") or 0),
        "queued": int(r.get("queued") or 0),
        "scheduled": int(r.get("scheduled") or 0),
        "avg_score": avg_score,
    }


async def get_recent_interviewees(company_id: str, limit: int = 10) -> list:
    """Returns the most recently created interviewees, newest first."""
    db = get_db()
    pipeline = _latest_per_candidate_pipeline(company_id, project=_LIST_PROJECT) + [
        {"$sort": {"created_at": -1}},
        {"$limit": limit},
    ]
    return await db.interviewees.aggregate(pipeline).to_list(limit)


async def get_paginated_interviewees(
    company_id: str,
    status_filter: str | None = None,
    limit: int = 20,
    skip: int = 0,
) -> tuple[int, list]:
    """
    Returns (total_count, page_of_docs) for the interviews table.
    Optionally filtered by status. Uses lean projection for speed.
    """
    db = get_db()
    pipeline = _latest_per_candidate_pipeline(company_id, project=_LIST_PROJECT)
    if status_filter:
        pipeline.append({"$match": {"status": status_filter}})
    pipeline.append({"$sort": {"created_at": -1}})
    pipeline.append(
        {
            "$facet": {
                "meta": [{"$count": "total"}],
                "docs": [{"$skip": skip}, {"$limit": limit}],
            }
        }
    )
    result = await db.interviewees.aggregate(pipeline).to_list(1)
    if not result:
        return 0, []
    meta = result[0].get("meta", [])
    docs = result[0].get("docs", [])
    total = meta[0]["total"] if meta else 0

    # Backfill form_title for older applicants that only stored form_id
    missing_ids = {
        d.get("form_id")
        for d in docs
        if d.get("form_id") and not d.get("form_title")
    }
    if missing_ids:
        forms = await db.apply_forms.find(
            {"company_id": company_id, "form_id": {"$in": list(missing_ids)}},
            {"form_id": 1, "title": 1},
        ).to_list(len(missing_ids))
        title_by_id = {f["form_id"]: f.get("title") for f in forms}
        for d in docs:
            if d.get("form_id") and not d.get("form_title"):
                d["form_title"] = title_by_id.get(d["form_id"]) or d.get("additional_info")

    return total, docs
