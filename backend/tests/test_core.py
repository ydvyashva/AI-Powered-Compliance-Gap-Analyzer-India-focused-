from app.services.extraction import extract_text, chunk_text
from app.services.analysis import risk_level, Verdict, basic_verdict

def test_chunking_and_risk():
    pages=[{"page":1,"text":"A"*1000}]
    chunks=chunk_text(pages,chunk_size=400,overlap=50)
    assert len(chunks)==3
    assert risk_level(5,5)== "Critical"

def test_llm_verdict_schema():
    verdict=Verdict(status="Gap",confidence=80,evidence_excerpt="",likelihood=4,impact=4,business_impact="Operational harm",remediation=["Define process","Assign owner"],owner="CISO",effort="Med")
    assert verdict.status=="Gap"

def test_basic_verdict_never_invents_evidence():
    control={"title":"Backup","theme":"Technological","requirement":"The organization should maintain backups and test recovery."}
    verdict=basic_verdict(control,[])
    assert verdict["status"]=="Gap"
    assert verdict["evidence_excerpt"]==""
