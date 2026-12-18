import hashlib
import json
import os
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict
import re
import math
import httpx

FRAMEWORK_DIR = Path(__file__).resolve().parents[2] / "data" / "frameworks"

class Verdict(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str = Field(pattern="^(Compliant|Partially Compliant|Gap|Not Applicable)$")
    confidence: int = Field(ge=0, le=100)
    evidence_excerpt: str
    likelihood: int = Field(ge=1, le=5)
    impact: int = Field(ge=1, le=5)
    business_impact: str
    remediation: list[str] = Field(min_length=2, max_length=4)
    owner: str
    effort: str = Field(pattern="^(Low|Med|High)$")

def load_framework(name):
    key = {"ISO/IEC 27001:2022":"iso27001","DPDP Act 2023":"dpdp","CERT-In 2022":"cert-in","RBI Basics":"rbi"}.get(name)
    if not key: return []
    path = FRAMEWORK_DIR / f"{key}.json"
    return json.loads(path.read_text(encoding="utf-8")).get("controls", []) if path.exists() else []

def risk_level(likelihood, impact):
    score = likelihood * impact
    if score >= 16: return "Critical"
    if score >= 10: return "High"
    if score >= 5: return "Medium"
    return "Low"

def retrieve_chunks(control, chunks, top_k=4):
    if not chunks: return []
    def terms(text):
        words = re.findall(r"[a-zA-Z]{4,}", text.lower())
        return set(words) - {"should","organization","regularly","information","security"}
    control_terms = terms(control["requirement"])
    def score(chunk):
        overlap = len(control_terms & terms(chunk["text"]))
        length = math.sqrt(len(control_terms) * max(len(terms(chunk["text"])), 1))
        return overlap / length if length else 0
    ranked = sorted(((score(c), c) for c in chunks), key=lambda x: x[0], reverse=True)
    return [item for _, item in ranked[:top_k]]

def basic_verdict(control, chunks):
    retrieved = retrieve_chunks(control, chunks)
    text = " ".join(c["text"] for c in retrieved).lower()
    terms = [w.lower() for w in control["requirement"].replace(",", " ").replace("/", " ").split() if len(w) > 5]
    hits = sum(1 for term in terms if term in text)
    evidence = retrieved[0]["text"][:500] if retrieved and hits > 0 else ""
    if not evidence:
        status = "Gap"
        confidence = 82
    elif hits >= max(3, len(set(terms)) * 0.45):
        status = "Compliant"
        confidence = min(88, 55 + hits * 5)
    else:
        status = "Partially Compliant"
        confidence = 60
    likelihood = 4 if status == "Gap" else (3 if status == "Partially Compliant" else 1)
    impact = 4
    return {
        "status":status, "confidence":confidence, "evidence_excerpt":evidence,
        "likelihood":likelihood, "impact":impact,
        "business_impact":"Failure may expose the organization to regulatory, security or operational harm.",
        "remediation":[
            f"Define an accountable process for {control['title'].lower()}.",
            "Assign an owner, collect evidence of implementation and review it regularly.",
            "Train relevant staff and record exceptions or approvals.",
        ],
        "owner":"CISO" if control["theme"] in ("Technological","Organizational") else "Compliance Lead",
        "effort":"Med"
    }

def llm_verdict(control, chunks):
    provider=os.getenv("LLM_PROVIDER","gemini").lower()
    evidence_text="\n\n".join(
        f"Source {i+1}: {chunk['text']}" for i,chunk in enumerate(chunks[:4])
    )
    prompt=(
        "Judge this compliance control using ONLY the supplied evidence. "
        "Never invent evidence. If there is no direct supporting evidence, status must be Gap and evidence_excerpt must be empty. "
        "Return only a JSON object with exactly these keys: status, confidence, evidence_excerpt, likelihood, impact, business_impact, remediation, owner, effort. "
        f"Control: {control['title']} - {control['requirement']}\nEvidence:\n{evidence_text or 'NO EVIDENCE'}"
    )
    try:
        if provider=="groq" and os.getenv("GROQ_API_KEY"):
            response=httpx.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization":f"Bearer {os.getenv('GROQ_API_KEY')}","Content-Type":"application/json"},
                json={"model":"llama-3.1-8b-instant","messages":[{"role":"user","content":prompt},{"role":"system","content":"Return strict JSON only."}],"temperature":0},
                timeout=20,
            )
            response.raise_for_status()
            raw=response.json()["choices"][0]["message"]["content"]
        elif os.getenv("GEMINI_API_KEY"):
            response=httpx.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={os.getenv('GEMINI_API_KEY')}",
                json={"contents":[{"parts":[{"text":prompt}]}],"generationConfig":{"temperature":0,"responseMimeType":"application/json"}},
                timeout=20,
            )
            response.raise_for_status()
            raw=response.json()["candidates"][0]["content"]["parts"][0]["text"]
        else:
            return None
        raw=raw.strip()
        if raw.startswith("```"):
            raw=raw.strip("`").replace("json\n","",1)
        return Verdict.model_validate_json(raw).model_dump()
    except Exception:
        return None
