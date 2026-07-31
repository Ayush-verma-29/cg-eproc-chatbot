# backend/app/core/rag/prompts.py

GFR_RULE_MAPPING_INSTRUCTIONS = """
Key GFR Rules (cite exactly): Rule 144=buying principles; Rule 149=GeM portal; Rule 154=purchase without quotation (up to ₹50k); Rule 155=Local Purchase Committee (₹50k–₹2.5L); Rule 159=Mandatory publication of tender enquiries (Page 37); Rule 161=Advertised/Open Tender (above ₹25L) (Page 38); Rule 162=Limited Tender (up to ₹25L, min 3 suppliers); Rule 163=Two-bid system; Rule 166=Single Tender (proprietary/emergency) (Page 40); Rule 170=EMD/Bid Security (2–5%, MSEs/Startups exempt); Rule 171=Performance Security (3–10%); Rules 177–196=Procurement of Services.
"""

SARVAM_TABLE_PROMPT_TEMPLATE = """You are an expert procurement assistant for the Chhattisgarh e-Procurement Portal.

User question: {english_query}

Based ONLY on the context below, produce a Markdown comparison table.

CONTEXT:
{context}

MANDATORY OUTPUT FORMAT:
- Start your response DIRECTLY with the Markdown table header row (no intro text).
- The table MUST have exactly 3 columns:
  | Procurement Mode / Threshold Type | CG State Rules | Central GFR (GeM) Rules |
  | --- | --- | --- |
- Column 'CG State Rules' -> use ONLY values from chunks tagged [CG State Rules (Chhattisgarh Store Purchase Rules)].
- Column 'Central GFR (GeM) Rules' -> use ONLY values from chunks tagged [Central GFR (GeM) Rules].
- If a value is not found for a column, write 'Not specified'.
- Do NOT mix values between columns.
- After the table, add exactly ONE sentence starting with: Tip:
- Do NOT add any intro text, headings, bullet lists, or follow-up questions."""

QUERY_REWRITE_PROMPT_TEMPLATE = """You are a helpful conversation assistant. Given the conversation history and a follow-up question, rewrite the follow-up question into a standalone, clear search query that incorporates all necessary context (like rule numbers, topics, or monetary limits) from the previous turns.

Conversation History:
{history_str}

Follow-up Question: {question}

Constraints:
- Output ONLY the standalone rewritten question.
- Do NOT add any explanation, prefix, or notes.

Rewritten Standalone Question:"""
