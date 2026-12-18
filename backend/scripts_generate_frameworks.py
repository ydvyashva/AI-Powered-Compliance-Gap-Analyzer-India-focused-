import json
from pathlib import Path

out = Path(__file__).resolve().parent / "data" / "frameworks"
out.mkdir(parents=True, exist_ok=True)

iso = {
    "A.5": ["Policies for information security","Information security roles","Segregation of duties","Management responsibilities","Contact with authorities","Contact with special interest groups","Threat intelligence","Information security in projects","Inventory of information","Acceptable use of information","Return of assets","Classification of information","Labelling of information","Handling of information","Rules for access control","Identity management","Authentication information","Access rights","Access control","Use of cryptography","Secure areas","Physical entry","Securing offices","Physical security monitoring","Protecting equipment","Security of assets off premises","Secure disposal or reuse","Clear desk and clear screen","Equipment maintenance","Secure removal","Cloud services","Change management","Technology acquisition","Backups","Redundancy","Logging","Monitoring","Privacy protection","Test information","Data masking","DLP","Malware","Vulnerabilities","Technical configuration","Source code","Application security","Security testing","Event logging","Security monitoring","Incident response","Evidence collection","Learning from incidents","Supplier risk","Supplier agreements","Supplier monitoring","Cloud supplier change","ICT continuity","Redundancy","Rules for information transfer","NDA","Intellectual property","External parties","IT records","Legal requirements","Privacy protection","Information security independent review","Compliance with policy","Compliance monitoring"],
}
# Build the official current numbering through three Annex sections.
controls = []

theme_titles = {
    "A.5": [
        "Policies for information security","Information security roles","Segregation of duties","Management responsibilities","Contact with authorities","Contact with special interest groups","Threat intelligence","Information security in project management","Inventory of information and assets","Acceptable use of information and assets","Return of assets","Classification of information","Labelling of information","Handling of information","Rules for access control","Identity management","Authentication information","Access rights","Access restriction","Use of cryptography","Physical security perimeters","Physical entry","Securing offices","Physical security monitoring","Protecting against physical threats","Protecting assets off premises","Secure disposal or reuse","Clear desk and clear screen","Equipment maintenance","Security removal","Cloud service security","Change management","Technology acquisition","Backup","Redundancy","Logging","Logging event monitoring"
    ],
    "A.6": ["Information security screening","Terms of employment","Information security awareness","Disciplinary process","Responsibilities after termination","Confidentiality agreements","Remote working","Reporting information security events"],
    "A.7": ["Physical perimeter","Physical entry","Securing offices","Physical security monitoring","Protecting against environmental threats","Working in secure areas","Clear desk and clear screen","Equipment siting","Protecting assets off premises","Storage media","Supporting utilities","Cabling security","Equipment maintenance","Secure disposal or reuse"],
    "A.8": ["User endpoint devices","Privileged access rights","Information access restriction","Access to source code","Secure authentication","Capacity management","Malware protection","Technical vulnerability management","Configuration management","Information deletion","Data masking","Data leakage prevention","Information backup","Redundancy","Logging","Monitoring activities","Clock synchronization","Use of privileged utility programs","Installation of software","Networks security","Network services security","Segregation in networks","Web filtering","Use of cryptography","Secure development life cycle","Application security requirements","Secure system architecture","Secure coding","Security testing","Outsourced development","Separation of environments","Change management","Test information","Protection of audit information"]
}
counter = {"A.5":0,"A.6":0,"A.7":0,"A.8":0}
# Explicit subcontrol IDs match Annex A categories and counts.
counts = {"A.5":37,"A.6":8,"A.7":14,"A.8":34}
for theme, total in counts.items():
    names = theme_titles[theme]
    for i in range(1,total+1):
        title = names[i-1] if i <= len(names) else f"{theme[2:]} security control {i}"
        controls.append({
            "id": f"{theme}.{i}",
            "theme": {"A.5":"Organizational","A.6":"People","A.7":"Physical","A.8":"Technological"}[theme],
            "title": title,
            "requirement": f"The organization should document, implement and regularly review measures for {title.lower()}, with accountable owners and evidence of operation."
        })
(out/"iso27001.json").write_text(json.dumps({"framework":"ISO/IEC 27001:2022","controls":controls},indent=2),encoding="utf-8")

dpdp = [
("DPDP-1","Notice and consent","Before or during collection, provide clear notice of the data, purposes and rights, and obtain valid consent."),
("DPDP-2","Purpose limitation","Use personal data only for the purposes described to the person and supported by consent or a permitted exception."),
("DPDP-3","Data principal rights","Provide a practical process for access, correction, completion, update, erasure and consent-withdrawal requests."),
("DPDP-4","Breach notification","Promptly identify, contain and report personal data breaches to affected individuals and the Data Protection Board as required."),
("DPDP-5","Children's data","Apply additional safeguards for children's personal data and verify age or guardian consent where required."),
("DPDP-6","Retention and erasure","Retain personal data only while needed for the stated purpose and delete or anonymize it when that purpose ends."),
("DPDP-7","Fiduciary duties","Maintain appropriate security safeguards, reasonable processes and accountability for handling personal data."),
("DPDP-8","Cross-border transfer","Restrict transfers to countries permitted by the Central Government and maintain contractual and security safeguards."),
]
(out/"dpdp.json").write_text(json.dumps({"framework":"India DPDP Act 2023","controls":[{"id":i,"theme":t,"title":t,"requirement":r} for i,t,r in dpdp]},indent=2),encoding="utf-8")

cert = [
("CERT-1","Incident reporting","Report reportable cyber incidents to CERT-In within six hours of becoming aware, with complete available details."),
("CERT-2","Log retention","Synchronize and retain specified system, network and security logs securely for at least 180 days."),
("CERT-3","NTP synchronization","Synchronize the clocks of systems and network devices to approved NTP or IST time sources."),
("CERT-4","Incident response","Maintain a process to detect, triage, preserve evidence, contain and recover from cyber incidents."),
("CERT-5","Contact details","Maintain accurate technical and security contact details and a responsible escalation route."),
("CERT-6","Service provider accountability","Ensure managed service providers and administrators follow reporting and evidence requirements."),
("CERT-7","Secure storage","Protect retained logs and incident evidence against unauthorized change or deletion."),
]
(out/"cert-in.json").write_text(json.dumps({"framework":"CERT-In Directions 2022","controls":[{"id":i,"theme":t,"title":t,"requirement":r} for i,t,r in cert]},indent=2),encoding="utf-8")

rbi = [
("RBI-1","Governance","Set clear board or senior-management accountability for technology and cyber security risk."),
("RBI-2","Risk assessment","Identify, classify and periodically reassess cyber risks to systems and sensitive information."),
("RBI-3","Access control","Use role-based access, strong authentication and regular review of privileged access."),
("RBI-4","Vulnerability management","Scan regularly, patch promptly and track closure of critical technology vulnerabilities."),
("RBI-5","Incident response","Operate documented incident detection, escalation, reporting and recovery procedures."),
("RBI-6","Logging and monitoring","Centralize logs, monitor unusual activity and protect monitoring records."),
("RBI-7","Third-party risk","Assess and monitor critical technology vendors, including access, continuity and incident responsibilities."),
("RBI-8","Cyber resilience","Maintain tested backups and recovery plans for essential regulated activities."),
]
(out/"rbi.json").write_text(json.dumps({"framework":"RBI IT/Cyber Security Basics","controls":[{"id":i,"theme":t,"title":t,"requirement":r} for i,t,r in rbi]},indent=2),encoding="utf-8")
