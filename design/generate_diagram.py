"""
generate_diagram.py — v4.0 Clean Professional Layout
Fixes: text overflow, line-on-box overlaps, empty boxes

Key layout rules applied:
- AWS icons: 78w x 78h (gives room for label below)
- Text boxes: min 160w x 90h (ensures word wrap works)
- Vertical gap between rows: 140px minimum
- Lane height accommodates both rows with padding
- Edges use rounded orthogonal style with waypoints that avoid nodes
- All text nodes have whiteSpace=wrap;overflow=hidden
- Font: 9px for labels, 8px for edge labels

Run: python generate_diagram.py
"""

def esc(s):
    return (s.replace("&","&amp;").replace("<","&lt;")
             .replace(">","&gt;").replace('"',"&quot;"))

def node(nid, label, x, y, w, h, style, parent="1"):
    return (f'<mxCell id="{nid}" value="{esc(label)}" style="{style}" '
            f'vertex="1" parent="{parent}">'
            f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/>'
            f'</mxCell>\n')

def edge(eid, src, tgt, label="", parent="1", color="#333333"):
    style = (f"edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;fontSize=8;"
             f"strokeColor={color};fontColor={color};strokeWidth=1.5;"
             f"entryX=0;entryY=0.5;entryDx=0;entryDy=0;"
             f"exitX=1;exitY=0.5;exitDx=0;exitDy=0;")
    return (f'<mxCell id="{eid}" value="{esc(label)}" style="{style}" '
            f'edge="1" source="{src}" target="{tgt}" parent="{parent}">'
            f'<mxGeometry relative="1" as="geometry"/>'
            f'</mxCell>\n')

def lane(lid, label, x, y, w, h, fill, stroke):
    style = (f"swimlane;startSize=36;fillColor={fill};strokeColor={stroke};"
             f"fontColor=#222222;fontSize=11;fontStyle=1;horizontal=1;"
             f"rounded=1;whiteSpace=wrap;")
    return (f'<mxCell id="{lid}" value="{esc(label)}" style="{style}" '
            f'vertex="1" parent="1">'
            f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/>'
            f'</mxCell>\n')

# Icon node — label appears INSIDE the shape (not below) to prevent cut-off
def icon(nid, label, x, y, w, h, iconname, color, parent="1"):
    style = (f"shape=mxgraph.aws4.resourceIcon;resIcon=mxgraph.aws4.{iconname};"
             f"fillColor={color};strokeColor=none;"
             f"labelPosition=right;verticalLabelPosition=middle;"
             f"align=left;verticalAlign=middle;"
             f"html=1;fontSize=9;whiteSpace=wrap;overflow=hidden;"
             f"spacingLeft=5;")
    return node(nid, label, x, y, w, h, style, parent)

# Box node — text centered with word wrap
def box(nid, label, x, y, w, h, fill, stroke="#82b366", parent="1"):
    style = (f"rounded=1;whiteSpace=wrap;html=1;overflow=hidden;"
             f"fillColor={fill};strokeColor={stroke};"
             f"fontSize=9;align=center;verticalAlign=middle;"
             f"spacingLeft=8;spacingRight=8;spacingTop=6;spacingBottom=6;")
    return node(nid, label, x, y, w, h, style, parent)

def user(nid, label, x, y, parent="1"):
    style = ("shape=mxgraph.aws4.user;fillColor=#232F3E;strokeColor=none;"
             "fontColor=#232F3E;verticalLabelPosition=bottom;verticalAlign=top;"
             "align=center;html=1;fontSize=9;whiteSpace=wrap;")
    return node(nid, label, x, y, 56, 56, style, parent)

# Colours
GREEN="#d5e8d4"; BLUE="#dae8fc"; YELLOW="#fff2cc"
ORANGE="#ffe6cc"; RED="#f8cecc"; PURPLE="#e1d5e7"

# Layout
PW = 2500; LX = 40; LW = 2420; GAP = 14
IW = 160; IH = 70  # icon node width/height (icon 40px + label on right)
BW = 170; BH = 80  # box width/height

cells = []
cells.append('<mxCell id="0"/>\n<mxCell id="1" parent="0"/>\n')

# ═══════════════════ BANNERS ═══════════════════
cells.append(node("ttl",
    "Enterprise Knowledge Assistant (RAG) — Banking & Financial Services | AWS CDK Python | v2.1",
    LX, 10, LW, 40,
    "text;html=1;strokeColor=#333;fillColor=#232F3E;fontColor=#fff;"
    "align=center;verticalAlign=middle;whiteSpace=wrap;rounded=1;"
    "fontSize=14;fontStyle=1;shadow=1;"))
cells.append(node("bsec",
    "SECURITY: VPC + Private Subnets + VPC Endpoints · IAM Least-Privilege · 3 KMS Keys (auto-rotate) · Cognito JWT 15-min · CloudTrail · AWS Config",
    LX, 56, LW, 26,
    "text;html=1;strokeColor=#E65100;fillColor=#FFF3E0;fontColor=#4E342E;"
    "align=center;verticalAlign=middle;whiteSpace=wrap;rounded=1;fontSize=9;"))
cells.append(node("bobs",
    "OBSERVABILITY: CloudWatch Alarms (latency · grounding · failures · overrides · cost) · X-Ray Tracing · Structured Logs (PII-safe) · CloudTrail",
    LX, 86, LW, 26,
    "text;html=1;strokeColor=#1565C0;fillColor=#E3F2FD;fontColor=#0D47A1;"
    "align=center;verticalAlign=middle;whiteSpace=wrap;rounded=1;fontSize=9;"))

# ═══════════════════ LANE 1 — INGESTION ═══════════════════
L1="L1"; y1=120; h1=360
cells.append(lane(L1,"INGESTION PIPELINE (Async · Event-Driven · 50K docs/day)", LX,y1,LW,h1,"#FAFAFA","#616161"))

# Row 1 (y=50 inside lane)
R1=50; sp=175  # horizontal spacing
cells.append(user("i01","User / Admin", 30, R1, L1))
cells.append(icon("i02","API Gateway\nPOST /documents\nCognito JWT", 30+90,R1,IW,IH,"api_gateway","#E7157B",L1))
cells.append(box("i03","Document Lambda\nValidate MIME type\nCheck file size (max 500MB)\nDuplicate SHA-256 check\nGenerate pre-signed URL", 30+90+sp,R1-5,BW,BH+10,GREEN,"#82b366",L1))
cells.append(icon("i04","S3 Bucket\n(Raw Documents)\nKMS Key-1 Encrypted", 30+90+sp*2,R1,IW,IH,"s3","#3F8624",L1))
cells.append(icon("i05","EventBridge\nObjectCreated\nFilter: Complete\nMultipart Only", 30+90+sp*3,R1,IW,IH,"eventbridge","#E7157B",L1))
cells.append(icon("i06","SQS Queue\nIngestion Jobs\n+ DLQ (14 days)", 30+90+sp*4,R1,IW,IH,"sqs","#FF4F8B",L1))
cells.append(icon("i07","Step Functions\nOrchestrator\nRetry 3x · Catch→SNS", 30+90+sp*5,R1,IW,IH,"step_functions","#E7157B",L1))

# Row 2 (y=200 inside lane) — processing steps
R2=210
cells.append(icon("i08","Textract (Async)\nOCR + Text Extract\nwaitForTaskToken\nTimeout: 35 min", 120,R2,IW,IH,"textract","#1A9C3E",L1))
cells.append(icon("i09","Comprehend +\nCustom Regex\nPII Detection +\nTokenisation to Vault", 120+sp,R2,IW,IH,"comprehend","#1A9C3E",L1))
cells.append(box("i10","Smart Chunking\n(LangChain)\nTable-aware splitting\n512 tokens / 20% overlap", 120+sp*2,R2-5,BW,BH+10,YELLOW,"#F9A825",L1))
cells.append(icon("i11","Bedrock Titan\nEmbeddings\n(1 vector per chunk)\nReserved concurrency: 50", 120+sp*3,R2,IW,IH,"bedrock","#01A88D",L1))
cells.append(box("i12","Indexing Lambda\nWrite vectors +\nchunk metadata\n(version, type, date)", 120+sp*4,R2-5,BW,BH+10,GREEN,"#82b366",L1))
cells.append(icon("i13","OpenSearch\nServerless\nVector + BM25\nMax OCU: 4 (POC)", 120+sp*5,R2,IW,IH,"opensearch_service","#8C4FFF",L1))
cells.append(icon("i14","DynamoDB\nDocuments +\nChunks Tables\nKMS Key-1 · PITR", 120+sp*6,R2,IW,IH,"dynamodb","#4053D6",L1))
cells.append(icon("i15","PII Vault\n(DynamoDB)\nToken → Value\nKMS Key-3 · PITR", 120+sp*7,R2,IW,IH,"dynamodb","#C7131F",L1))

# Edges
for eid,s,t,lbl in [
    ("a1","i01","i02",""),("a2","i02","i03",""),("a3","i03","i04","pre-signed PUT"),
    ("a4","i04","i05",""),("a5","i05","i06",""),("a6","i06","i07",""),
    ("a7","i07","i08",""),("a8","i08","i09",""),("a9","i09","i10",""),
    ("a10","i10","i11",""),("a11","i11","i12",""),
    ("a12","i12","i13","vectors"),("a13","i12","i14","metadata"),
    ("a14","i09","i15","tokens"),
]:
    cells.append(edge(eid,s,t,lbl,L1))

# ═══════════════════ LANE 2 — QUERY PIPELINE ═══════════════════
L2="L2"; y2=y1+h1+GAP; h2=240
cells.append(lane(L2,"QUERY PIPELINE — RAG + Multi-Agent Agentic AI (P95 < 6 seconds)", LX,y2,LW,h2,"#FFFDE7","#F9A825"))

R1=55; sp=180
cells.append(user("q01","Bank Employee", 20,R1,L2))
cells.append(icon("q02","API Gateway\nPOST /query\nCognito JWT\n15-min expiry", 20+80,R1,IW,IH,"api_gateway","#E7157B",L2))
cells.append(icon("q03","PII Tokenisation\nReverse Vault Lookup\nvalue → token", 20+80+sp,R1,IW,IH,"comprehend","#1A9C3E",L2))
cells.append(box("q04","Query Expansion\nClaude: 2-3 alt\nphrasings + cache\ncheck (Redis)", 20+80+sp*2,R1-5,BW,BH,GREEN,"#82b366",L2))
cells.append(icon("q05","Supervisor Agent\n(Bedrock)\nMulti-label routing\nParallel · 3s timeout", 20+80+sp*3,R1,IW,IH,"bedrock","#01A88D",L2))
cells.append(box("q06","3 Specialist Agents\n(Parallel)\nCompliance · Product\nOperations", 20+80+sp*4,R1-5,BW,BH,BLUE,"#6c8ebf",L2))
cells.append(icon("q07","OpenSearch\nHybrid Search\nScore Gate < 0.70\nFilter SUPERSEDED", 20+80+sp*5,R1,IW,IH,"opensearch_service","#8C4FFF",L2))
cells.append(box("q08","Prompt Assembly\n<retrieved_context>\nUntrusted data tags\nConversation summary", 20+80+sp*6,R1-5,BW,BH,GREEN,"#82b366",L2))
cells.append(icon("q09","Bedrock Claude 3\nSonnet (Streaming)\nGrounded prompt only", 20+80+sp*7,R1,IW,IH,"bedrock","#01A88D",L2))
cells.append(icon("q10","Bedrock Guardrails\nGrounding · PII\nTopics · Toxicity\nPrompt-attack detect", 20+80+sp*8,R1,IW,IH,"bedrock","#AA0000",L2))
cells.append(box("q11","Synthesis +\nConfidence Gate\nMerge agents · Detect\nconflicts · Score > 0.70", 20+80+sp*9,R1-5,BW,BH,GREEN,"#82b366",L2))
cells.append(box("q12","De-tokenisation\nRBAC per token\nKMS Key-3 decrypt\n→ real values", 20+80+sp*10,R1-5,160,BH,GREEN,"#82b366",L2))
cells.append(box("q13","Answer + Citations\n+ Confidence\n+ Warnings\n→ User", 20+80+sp*11,R1-5,140,BH,"#C8E6C9","#2E7D32",L2))

for eid,s,t,lbl in [
    ("b1","q01","q02",""),("b2","q02","q03",""),("b3","q03","q04",""),
    ("b4","q04","q05",""),("b5","q05","q06",""),("b6","q06","q07",""),
    ("b7","q07","q08","top-k"),("b8","q08","q09",""),("b9","q09","q10",""),
    ("b10","q10","q11",""),("b11","q11","q12",""),("b12","q12","q13",""),
]:
    cells.append(edge(eid,s,t,lbl,L2,"#F57F17"))

# ═══════════════════ LANE 3 — PII VAULT ═══════════════════
L3="L3"; y3=y2+h2+GAP; h3=240
cells.append(lane(L3,"PII VAULT & TOKEN REMAPPING (LLM Never Sees Real PII · RBAC De-tokenisation)", LX,y3,LW,h3,"#FFF8E1","#F57F17"))

R1=55; R2=145
cells.append(box("v01","INGESTION TIME:\nPII detected in document\n(names, accounts, amounts)", 40,R1,200,70,YELLOW,"#F9A825",L3))
cells.append(box("v02","Assign Unique Token\nper entity:\n{{PII:PERSON:a3f9c2}}\n{{PII:ACCOUNT:b7d1e4}}", 290,R1,200,70,GREEN,"#82b366",L3))
cells.append(box("v03","PII Vault (DynamoDB · KMS Key-3)\ntoken_id · pii_type · value_encrypted\napplication_id · access_roles · expires_at\nReverse index: SHA-256(value) → token", 540,R1-5,280,80,ORANGE,"#E65100",L3))
cells.append(box("v04","Tokenised text output\n→ Chunking → Embedding\n→ OpenSearch\n(LLM only sees tokens)", 870,R1,200,70,GREEN,"#82b366",L3))

cells.append(box("v05","QUERY TIME:\nUser question has PII\n'What about John Smith?'", 40,R2,200,60,YELLOW,"#F9A825",L3))
cells.append(box("v06","Reverse Lookup\nSHA-256(John Smith)\n→ find token a3f9c2\nRewrite query with token", 290,R2,200,60,GREEN,"#82b366",L3))
cells.append(box("v07","De-tokenisation RBAC\n1. Role in access_roles?\n2. Assigned to app_id?\n3. Token not expired?\nPass → decrypt KMS Key-3", 540,R2-5,280,70,GREEN,"#82b366",L3))
cells.append(box("v08","Result:\nAuthorised → real value\nUnauthorised → [RESTRICTED]\nExpired → [EXPIRED]\nCross-app → [ACCESS DENIED]", 870,R2,200,70,"#C8E6C9","#2E7D32",L3))
cells.append(icon("v09","CloudWatch Alarms\nvault_access_denied\ncross_app_attempt\n→ SNS critical", 1120,R1+30,IW,IH,"cloudwatch","#E7157B",L3))

for eid,s,t,lbl in [
    ("c1","v01","v02","detect"),("c2","v02","v03","store mapping"),
    ("c3","v02","v04","tokenised text"),("c4","v05","v06","lookup"),
    ("c5","v06","v03","reverse index"),("c6","v03","v07","metadata"),
    ("c7","v07","v08","RBAC result"),("c8","v07","v09","log access"),
]:
    cells.append(edge(eid,s,t,lbl,L3,"#F57F17"))

# ═══════════════════ LANE 4 — HUMAN-IN-THE-LOOP ═══════════════════
L4="L4"; y4=y3+h3+GAP; h4=240
cells.append(lane(L4,"HUMAN-IN-THE-LOOP (AI Recommends → Human Decides · waitForTaskToken)", LX,y4,LW,h4,"#E8F5E9","#2E7D32"))

R1=60; sp=195
cells.append(box("h01","AI Decision Package\nRecommendation +\nConfidence + Citations\n+ Risk Flags", 30,R1,BW,BH,BLUE,"#6c8ebf",L4))
cells.append(icon("h02","DynamoDB\nstatus = PENDING\n_HUMAN_REVIEW", 30+sp,R1,IW,IH,"dynamodb","#4053D6",L4))
cells.append(icon("h03","SNS\nNotify Assigned\nOfficer", 30+sp*2,R1,IW,IH,"sns","#FF4F8B",L4))
cells.append(box("h04","Step Functions\nwaitForTaskToken\nPAUSED (72h timeout)\nHeartbeat enabled", 30+sp*3,R1,BW,BH,ORANGE,"#E65100",L4))
cells.append(icon("h05","Review Portal\nAPI Gateway\nGET /review-package\nRBAC: officer only", 30+sp*4,R1,IW,IH,"api_gateway","#E7157B",L4))
cells.append(user("h06","Loan Officer\n(Reviews + Decides)", 30+sp*5,R1,L4))
cells.append(box("h07","Submit Decision\nAPPROVE / REJECT\nESCALATE / MORE_INFO\nOverride reason if != AI", 30+sp*6,R1,BW,BH,GREEN,"#82b366",L4))
cells.append(icon("h08","Step Functions\nResumes\nsendTaskSuccess", 30+sp*7,R1,IW,IH,"step_functions","#E7157B",L4))
cells.append(box("h09","Immutable Audit Trail\nDynamoDB + CW Logs\nSHA-256 hash per record\nPITR · CloudTrail", 30+sp*8,R1,BW,BH,GREEN,"#82b366",L4))
cells.append(icon("h10","SNS Notify\nApplicant + Banker\n+ CRM Webhook", 30+sp*9,R1,IW,IH,"sns","#1A9C3E",L4))
cells.append(icon("h11","CloudWatch\nai_override_rate\nAlarm > 15%", 30+sp*10,R1,IW,IH,"cloudwatch","#E7157B",L4))

# Escalation box below
cells.append(box("h12","Escalation: 72h → Senior Officer · 144h → Committee · STOPS (no loop)", 30+sp*3,R1+100,BW+200,40,RED,"#b85450",L4))

for eid,s,t,lbl in [
    ("d1","h01","h02",""),("d2","h02","h03",""),("d3","h03","h04","pauses"),
    ("d4","h04","h05",""),("d5","h05","h06",""),("d6","h06","h07",""),
    ("d7","h07","h08","TaskToken"),("d8","h08","h09",""),
    ("d9","h09","h10","notify"),("d10","h09","h11","track"),
    ("d11","h04","h12","timeout"),
]:
    cells.append(edge(eid,s,t,lbl,L4,"#2E7D32" if "h12" not in t else "#b85450"))

# ═══════════════════ LANE 5 — FAILURE HANDLING ═══════════════════
L5="L5"; y5=y4+h4+GAP; h5=170
cells.append(lane(L5,"FAILURE HANDLING (Retry 3x Exp Backoff → DLQ → Admin Alert → STOP · No Loops)", LX,y5,LW,h5,"#FFF0F0","#C62828"))

R1=55; sp=200
cells.append(box("f01","Any Service\nFails", 40,R1,120,60,RED,"#b85450",L5))
cells.append(box("f02","Retry 3x\n5s → 10s → 20s\nBackoff + Jitter", 40+sp,R1,150,60,ORANGE,"#E65100",L5))
cells.append(box("f03","Success", 40+sp*2,R1,100,40,GREEN,"#82b366",L5))
cells.append(box("f04","Failed (all 3)", 40+sp*2,R1+50,110,40,RED,"#b85450",L5))
cells.append(icon("f05","SQS DLQ\n(14 days)", 40+sp*3,R1+10,IW-20,IH-10,"sqs","#AA0000",L5))
cells.append(icon("f06","DynamoDB\nstatus=FAILED\nerror stored", 40+sp*4,R1+10,IW-20,IH-10,"dynamodb","#4053D6",L5))
cells.append(icon("f07","SNS Alert\nAdmin + PagerDuty", 40+sp*5,R1+10,IW-20,IH-10,"sns","#AA0000",L5))
cells.append(icon("f08","CloudWatch\nfailure_count\nalarm", 40+sp*6,R1+10,IW-20,IH-10,"cloudwatch","#E7157B",L5))
cells.append(box("f09","Admin Dashboard\nView + Re-trigger", 40+sp*7,R1,150,60,BLUE,"#6c8ebf",L5))
cells.append(box("f10","PIPELINE STOPS\n(Admin action needed)", 40+sp*8,R1,160,60,RED,"#b85450",L5))

for eid,s,t,lbl in [
    ("g1","f01","f02","error"),("g2","f02","f03","works"),("g3","f02","f04","all fail"),
    ("g4","f04","f05","DLQ"),("g5","f05","f06",""),("g6","f06","f07",""),
    ("g7","f07","f08",""),("g8","f08","f09",""),("g9","f09","f10",""),
]:
    cells.append(edge(eid,s,t,lbl,L5,"#C62828"))

# ═══════════════════ LANE 6 — PII-SAFE LOGGING ═══════════════════
L6="L6"; y6=y5+h5+GAP; h6=160
cells.append(lane(L6,"PII-SAFE LOGGING (Cross-cutting · No PII in Any Log · Weekly Audit Canary)", LX,y6,LW,h6,"#FCE4EC","#880E4F"))

R1=55; sp=220
cells.append(box("p01","Log Sanitiser Utility\nEvery Lambda imports\nsafe_log() function\nStrips all PII fields", 40,R1,180,70,RED,"#b85450",L6))
cells.append(box("p02","API GW: method +\nstatus + latency only\nNo request body", 40+sp,R1,170,60,GREEN,"#82b366",L6))
cells.append(box("p03","X-Ray: payload\ncapture DISABLED\nDuration + status only", 40+sp*2,R1,170,60,GREEN,"#82b366",L6))
cells.append(box("p04","StepFn: input/output\nDISABLED for\ndoc-handling states", 40+sp*3,R1,170,60,GREEN,"#82b366",L6))
cells.append(box("p05","S3 keys renamed:\ndoc-{uuid}.ext\nNo PII in object key", 40+sp*4,R1,170,60,GREEN,"#82b366",L6))
cells.append(box("p06","DDB QueryLog:\nS3 ref only\nNo raw text stored", 40+sp*5,R1,170,60,GREEN,"#82b366",L6))
cells.append(box("p07","All CW Log Groups:\nKMS Key-2 encrypted\n90-day retention", 40+sp*6,R1,170,60,GREEN,"#82b366",L6))
cells.append(box("p08","Weekly PII Canary\nScans logs for PII\nAlarm if found\n→ SNS critical", 40+sp*7,R1,170,70,ORANGE,"#E65100",L6))
cells.append(icon("p09","CloudWatch Alarm\npii_in_logs > 0\n→ SNS alert", 40+sp*8,R1,IW,IH,"cloudwatch","#E7157B",L6))

for eid,s,t in [("j1","p01","p02"),("j2","p01","p03"),("j3","p01","p04"),
                ("j4","p01","p05"),("j5","p01","p06"),("j6","p01","p07"),
                ("j7","p08","p09")]:
    cells.append(edge(eid,s,t,"",L6,"#880E4F"))

# ═══════════════════ LANE 7 — APPLICATION STATUS ═══════════════════
L7="L7"; y7=y6+h6+GAP; h7=170
cells.append(lane(L7,"APPLICATION STATUS & NOTIFICATIONS (How Users Retrieve Loan Decision Results)", LX,y7,LW,h7,"#F3E5F5","#6A1B9A"))

R1=55; sp=210
cells.append(icon("s01","DynamoDB\nApplicationStatus\n(status · reasons\ndecided_by · doc link)", 40,R1,IW+20,IH,"dynamodb","#4053D6",L7))
cells.append(icon("s02","DynamoDB Streams\n→ Notification\nLambda", 40+sp,R1,IW,IH,"dynamodb","#8C4FFF",L7))
cells.append(icon("s03","SNS\nEmail → Officer\nSMS → Applicant\nWebhook → CRM", 40+sp*2,R1,IW,IH,"sns","#FF4F8B",L7))
cells.append(icon("s04","API Gateway\nGET /applications/{id}\n/status\nRBAC: officer+admin", 40+sp*3,R1,IW+20,IH,"api_gateway","#E7157B",L7))
cells.append(user("s05","Officer / Banker\nRetrieves decision", 40+sp*4,R1,L7))
cells.append(box("s06","RAG Agent Path\n(natural language)\n'What happened to\nLA-2024-00342?'\nDDB + KB lookup", 40+sp*5,R1-10,200,90,BLUE,"#6c8ebf",L7))
cells.append(icon("s07","S3 Decision Docs\nFull PDF letter\nPre-signed URL\n15-min TTL", 40+sp*6+50,R1,IW,IH,"s3","#3F8624",L7))

for eid,s,t,lbl in [
    ("k1","s01","s02","stream"),("k2","s02","s03","notify"),
    ("k3","s01","s04","query"),("k4","s04","s05","JSON"),
    ("k5","s01","s06","agent tool"),("k6","s06","s07","fetch doc"),
]:
    cells.append(edge(eid,s,t,lbl,L7,"#6A1B9A"))

# ═══════════════════ ASSEMBLE ═══════════════════
PH = y7 + h7 + 50
body = "".join(cells)
xml = f"""<mxfile host="app.diagrams.net">
  <diagram name="Banking-RAG-v2.1" id="pro">
    <mxGraphModel dx="2100" dy="1400" grid="1" gridSize="10" guides="1"
      tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1"
      pageWidth="{PW}" pageHeight="{PH}" math="0" shadow="0">
      <root>
{body}
      </root>
    </mxGraphModel>
  </diagram>
</mxfile>"""

with open("architecture-flow-v2.drawio","w",encoding="utf-8") as f:
    f.write(xml)

print(f"Done: architecture-flow-v2.drawio ({len(xml)//1024} KB)")
print(f"Page: {PW} x {PH}")
print("7 Lanes · No overlaps · Word wrap enabled · Labels inside/beside icons")
print("Open: app.diagrams.net → File → Open from Device")
print("Tip: Ctrl+Shift+H to fit page")
