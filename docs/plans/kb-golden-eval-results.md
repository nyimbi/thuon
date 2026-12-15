# KB golden eval — results

Deterministic eval (no LLM): retrieval via `NotebookCap._retrieve` (hybrid, limit 8); baseline context = 700-char chunk excerpts; after context = same + certified-relation neighbourhood (temp ontology rebuilt from retrieved chunks, extracted relations certified) via `NotebookCap._context`.

- recall@8: **1.0**
- MRR: **0.912**
- evidence in context (all): before 0.5 → after 0.7
- evidence in context (context questions, 10): before 0.0 → after 0.4

Interpretation: retrieval questions are answered from chunk excerpts alone (evidence_before already 1.0 there). Context questions are constructed so the relation triple sits past the 700-char excerpt truncation (before = 0.0 by construction); certified-relation injection recovers the triples whose subject is among the first extracted entities and whose line survives the 12-line neighbourhood cap (after < 1.0 because of those caps and noisy extraction on notes). The lift is a ceiling: it assumes the retrieved set's relations are certified, which is the item-5 premise.

| id | kind | rank | evidence before | evidence after | question |
|---|---|---|---|---|---|
| r1 | retrieval | 1 | True | True | What does the document titled "Become a Front End Developer - Learn Interactivel |
| r2 | retrieval | 1 | True | True | What does the document titled "Free Online AWS Courses" say? |
| r3 | retrieval | 1 | True | True | What does the document titled "FSDL 2022 - The Full Stack" say? |
| r4 | retrieval | 1 | True | True | What does the document titled "getlago/lago: Open Source Metering and Usage Base |
| r5 | retrieval | 1 | True | True | What does the document titled "How To Develop A Payment Gateway: Your Hands-On G |
| r6 | retrieval | 1 | True | True | What does the document titled "Lago - The open-source Stripe Billing alternative |
| r7 | retrieval | 4 | True | True | What does the document titled "mail.google.com" say? |
| r8 | retrieval | 1 | True | True | What does the document titled "Payment Switch: The Base of a Payments Architectu |
| r9 | retrieval | 2 | True | True | What does the document titled "Welcome to Rosetta Stone!" say? |
| r10 | retrieval | 1 | True | True | What does the document titled "Business/Deliverables for 25th August Meeting.txt |
| c1 | context | 1 | False | True | In the document about Cloning Mac Drive, what connects Mobile Documents and Mac? |
| c2 | context | 1 | False | True | In the document about Installing Wifi Firmware in Linux, what connects Mobile Do |
| c3 | context | 2 | False | False | In the document about Mindsmith Contacts, what connects Company Locations We and |
| c4 | context | 1 | False | True | In the document about National Counterterrorism Center  Groups, what connects Mo |
| c5 | context | 1 | False | False | In the document about Philosophy Behind the VR Software, what connects Source an |
| c6 | context | 1 | False | False | In the document about PwC Interview, what connects Position and Delta Corner? |
| c7 | context | 1 | False | False | In the document about Rolling your own VPS with multiple meteornodejs apps  Prod |
| c8 | context | 1 | False | False | In the document about Rolling your own VPS with multiple meteornodejs apps  Prod |
| c9 | context | 1 | False | False | In the document about Social Media andthe US Election, what connects Consuming t |
| c10 | context | 1 | False | True | In the document about Wife Job Description, what connects Mobile Documents and K |
