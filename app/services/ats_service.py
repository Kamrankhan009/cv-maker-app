import re
from collections import Counter
from typing import Any

from app.schemas.ats import AtsGapResponse, AtsIssue, AtsScoreResponse

STOPWORDS = {
    "a",
    "an",
    "the",
    "and",
    "or",
    "to",
    "of",
    "in",
    "for",
    "on",
    "with",
    "at",
    "by",
    "from",
    "as",
    "is",
    "are",
    "be",
    "this",
    "that",
    "your",
    "you",
    "we",
    "our",
    "will",
    "can",
    "have",
    "has",
    "been",
    "using",
    "use",
    "used",
    "work",
    "team",
    "role",
    "job",
    "experience",
    "years",
}


def score_resume(content: dict[str, Any], job_description: str | None = None) -> AtsScoreResponse:
    issues: list[AtsIssue] = []
    checks: dict[str, Any] = {}
    score = 100.0

    basics = content.get("basics") or {}
    work = content.get("work") or []
    education = content.get("education") or []
    skills = content.get("skills") or []

    if not basics.get("name"):
        issues.append(AtsIssue(code="missing_name", severity="high", message="Add your full name"))
        score -= 15
        checks["has_name"] = False
    else:
        checks["has_name"] = True

    if not basics.get("email"):
        issues.append(AtsIssue(code="missing_email", severity="high", message="Add a contact email"))
        score -= 12
        checks["has_email"] = False
    else:
        checks["has_email"] = True

    if not basics.get("phone"):
        issues.append(AtsIssue(code="missing_phone", severity="medium", message="Add a phone number"))
        score -= 5
        checks["has_phone"] = False
    else:
        checks["has_phone"] = True

    if not basics.get("summary") or len(str(basics.get("summary"))) < 40:
        issues.append(
            AtsIssue(
                code="weak_summary",
                severity="medium",
                message="Add a professional summary (40+ characters)",
            )
        )
        score -= 8
        checks["has_summary"] = False
    else:
        checks["has_summary"] = True

    if len(work) == 0:
        issues.append(
            AtsIssue(code="missing_experience", severity="high", message="Add at least one work experience")
        )
        score -= 20
        checks["has_experience"] = False
    else:
        checks["has_experience"] = True
        bullet_count = sum(len(w.get("summary") or []) for w in work)
        checks["experience_bullets"] = bullet_count
        if bullet_count < 3:
            issues.append(
                AtsIssue(
                    code="few_bullets",
                    severity="medium",
                    message="Add more achievement bullets under experience",
                )
            )
            score -= 8

    if len(education) == 0:
        issues.append(
            AtsIssue(code="missing_education", severity="medium", message="Add education history")
        )
        score -= 8
        checks["has_education"] = False
    else:
        checks["has_education"] = True

    if len(skills) < 3:
        issues.append(
            AtsIssue(code="few_skills", severity="medium", message="List at least 3 skills")
        )
        score -= 8
        checks["skills_count"] = len(skills)
    else:
        checks["skills_count"] = len(skills)

    word_count = _word_count(content)
    checks["word_count"] = word_count
    if word_count < 150:
        issues.append(
            AtsIssue(code="too_short", severity="medium", message="Resume looks too short for ATS parsers")
        )
        score -= 10
    elif word_count > 1200:
        issues.append(
            AtsIssue(code="too_long", severity="low", message="Consider tightening to ~1–2 pages")
        )
        score -= 4

    if job_description:
        gap = keyword_gap(content, job_description)
        checks["job_match_rate"] = gap.match_rate
        if gap.match_rate < 50:
            issues.append(
                AtsIssue(
                    code="low_keyword_match",
                    severity="high",
                    message=f"Only {gap.match_rate:.0f}% keyword match with the job description",
                )
            )
            score -= 15
        elif gap.match_rate < 70:
            issues.append(
                AtsIssue(
                    code="medium_keyword_match",
                    severity="medium",
                    message=f"Keyword match is {gap.match_rate:.0f}%; add missing skills",
                )
            )
            score -= 7

    score = max(0.0, min(100.0, round(score, 1)))
    return AtsScoreResponse(score=score, issues=issues, checks=checks)


def keyword_gap(content: dict[str, Any], job_description: str) -> AtsGapResponse:
    jd_tokens = _keywords(job_description)
    resume_tokens = _keywords(_flatten_content(content))
    if not jd_tokens:
        return AtsGapResponse(match_rate=0.0, matched_keywords=[], missing_keywords=[], resume_keywords=sorted(resume_tokens))

    # Prefer JD terms that appear at least twice or are capitalized-like tech tokens length>=2
    jd_counts = Counter(_tokenize(job_description))
    important = {t for t in jd_tokens if jd_counts[t] >= 1 and len(t) > 2}
    matched = sorted(important & resume_tokens)
    missing = sorted(important - resume_tokens)
    match_rate = (len(matched) / len(important) * 100.0) if important else 0.0
    return AtsGapResponse(
        match_rate=round(match_rate, 1),
        matched_keywords=matched[:50],
        missing_keywords=missing[:50],
        resume_keywords=sorted(resume_tokens)[:80],
    )


def _tokenize(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-zA-Z][a-zA-Z0-9+#.\-]{1,}", text.lower()) if t not in STOPWORDS]


def _keywords(text: str) -> set[str]:
    return set(_tokenize(text))


def _flatten_content(content: dict[str, Any]) -> str:
    parts: list[str] = []
    basics = content.get("basics") or {}
    for key in ("name", "label", "summary", "location"):
        if basics.get(key):
            parts.append(str(basics[key]))
    for section in ("work", "education", "projects", "skills", "certificates", "languages"):
        for item in content.get(section) or []:
            if isinstance(item, dict):
                parts.extend(str(v) for v in item.values() if isinstance(v, (str, int, float)))
                for v in item.values():
                    if isinstance(v, list):
                        parts.extend(str(x) for x in v)
    return " ".join(parts)


def _word_count(content: dict[str, Any]) -> int:
    return len(_tokenize(_flatten_content(content)))
