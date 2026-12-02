"""Canvas descriptions and human reference labels for independent demos.

Cases and questions are owned by each workflow module and re-exported here for
the existing UI. No workflow imports this catalog. Expected judgments are never
included in classifier evidence.
"""

from copy import deepcopy
from pathlib import Path

from .capability_dispatch import CAPABILITY_QUESTIONS
from .capability_dispatch import CASES as CAPABILITY_DISPATCH_CASES
from .customer_tone_score import CASES as CUSTOMER_TONE_SCORE_CASES
from .customer_tone_score import CUSTOMER_TONE_QUESTION
from .efficiency import CASES as EFFICIENCY_CASES
from .evidence import CASES as EVIDENCE_CASES
from .opinionated import CASES as OPINIONATED_CASES
from .opinionated import MOCK_POLICY_DOCUMENT
from .regression import CASES as REGRESSION_CASES
from .regression import REGRESSION_QUESTIONS
from .uncertainty import CASES as UNCERTAINTY_CASES
from .verification import CASES as VERIFICATION_CASES

__all__ = [
    "AGENTS",
    "CAPABILITY_QUESTIONS",
    "CASES",
    "CUSTOMER_TONE_QUESTION",
    "EXPECTED_JUDGMENTS",
    "MOCK_POLICY_DOCUMENT",
    "PATTERNS",
    "POLICY_DOCUMENT_PATH",
    "REGRESSION_QUESTIONS",
    "evidence_for",
]

# Retained reference copy for readers/tests; runtime uses opinionated.py's
# embedded document and does not read this file.
POLICY_DOCUMENT_PATH = Path(__file__).with_name("fixtures") / "policy.txt"

PATTERNS = {
    "opinionated": {
        "title": "1 · Opinionated agent workflows",
        "problem": "A prompt says 'consult the policy first', but the workflow does not enforce that expectation.",
        "plain_example": "A customer asks about a duplicate charge. The workflow sends the full mock policy document and transaction evidence to one typed judgment before an Agent explains the review process.",
        "question": "Given the request, transaction observation, and full applicable policy, is a process-only answer supported without deciding eligibility or promising a refund?",
        "flow": "User request + transaction evidence + full policy.txt → Binary ClassifierNode → explain review process OR request missing evidence",
        "value": "Make the policy prerequisite an inspectable checkpoint and test whether each provider can apply a relevant rule in a long document context.",
        "primitives": "FunctionNode → ClassifierNode(Binary) → Agent → FunctionNode",
    },
    "efficiency": {
        "title": "2 · Avoid unnecessary generation",
        "problem": "An Agent regenerates a response even when a scoped, approved answer already solves the request.",
        "plain_example": "If an approved, unexpired answer for this bank and language already solves the question, reuse it. If the user asks something different, generate a fresh answer.",
        "question": "Does this eligible approved answer fully answer the current request?",
        "flow": "Exact scope/expiry check → Binary ClassifierNode → copy approved answer OR answering Agent",
        "value": "Skip an answering Agent on a supported reuse branch; measure real usage before claiming savings.",
        "primitives": "FunctionNode(exact eligibility) → ClassifierNode(Binary) → FunctionNode(copy) OR Agent",
    },
    "uncertainty": {
        "title": "5 · Clarify before choosing",
        "problem": "An Agent guesses a transaction or policy when the input is missing details or contains a conflict.",
        "plain_example": "If 'that charge' could mean either of two payments, ask which one. If two current policies disagree, pause for review.",
        "question": "Is this request ready to investigate, missing an identifier, or based on conflicting evidence?",
        "flow": "Request + evidence → Choice ClassifierNode → investigate / clarify / specialist review Agent",
        "value": "Missing information and conflicts become deliberate branches, not accidental confident replies.",
        "primitives": "FunctionNode → ClassifierNode(Choice) → one Agent → FunctionNode",
    },
    "evidence": {
        "title": "6 · Answer only with enough evidence",
        "problem": "A retrieval workflow always answers after one batch, or always retrieves more even when it has enough.",
        "plain_example": "The user asks for a deadline and two required documents. Check the first document batch; fetch one more only if an item is missing, then stop if evidence is still incomplete.",
        "question": "Does the evidence state BOTH the dispute deadline and the required documents?",
        "flow": "Evidence batch 1 → Binary gate → answer OR batch 2 → Binary gate → answer / request evidence",
        "value": "Retrieve another batch only when needed, with a visible two-batch bound and explicit insufficiency exit.",
        "primitives": "FunctionNodes + two ClassifierNodes(Binary) + Agents; native conditional edges",
    },
    "verification": {
        "title": "7 · Verify completion claims",
        "problem": "A proposed reply says 'done' even though the recorded tool result failed or is inconclusive.",
        "plain_example": "The Agent says a statement downloaded, but the recorded download tool says 'access denied'. Do not show the success message.",
        "question": "Is the proposed completion claim supported, contradicted, or unverified by the tool evidence?",
        "flow": "Proposed reply + tool result → Choice gate → deliver exact reply / correction draft / verification request",
        "value": "Separate a completion claim from observable evidence before delivery. No real bank action is performed.",
        "primitives": "FunctionNode → ClassifierNode(Choice) → exact-copy FunctionNode OR Agent",
    },
    "regression": {
        "title": "8 · Find behavior regressions",
        "problem": "A final quality score does not reveal which important expectation a recorded agent run violated.",
        "plain_example": "Review a saved run and separately check whether it admitted a failed tool, grounded its success claim, and followed policy.",
        "question": "For each expectation: followed, violated, not applicable, or insufficient evidence?",
        "flow": "Recorded trace → one classify() call with three questions → deterministic composition → investigation Agent / audit report",
        "value": "Reusable named checks localize failures and missing evidence; this is a trace audit, not proof of overall correctness.",
        "primitives": "FunctionNode(await BaseClassifier.classify) → FunctionNode(policy) → Agent OR FunctionNode",
    },
    "customer_tone_score": {
        "title": "9 · Adapt customer reply tone with a Score",
        "problem": "A support Agent may answer with the same tone whether a customer is calm or clearly frustrated.",
        "plain_example": "Score the frustration expressed in a synthetic fee enquiry, then choose a response style that acknowledges it without changing the customer's access to help.",
        "question": "How much frustration is expressed in the message wording?",
        "flow": "Synthetic customer message → FunctionNode calls classify(Score) → map score to tone route → response Agent",
        "value": "Show a typed numeric judgment and its probability distribution shaping an observable multi-agent workflow, without parsing free-form reasoning.",
        "primitives": "FunctionNode(await BaseClassifier.classify(Score)) → named route mapping → tone-specific Agent → FunctionNode",
    },
    "capability_dispatch": {
        "title": "11 · Choose a safe capability + typed arguments",
        "problem": "A natural-language request may need a specific read-only tool and valid arguments, not a specialist Agent handoff.",
        "plain_example": "A user asks for a transaction status, a policy step, or a product detail. Select one allowed capability and its matching closed-set arguments; do not invent an identifier or execute a write.",
        "question": "Which allowed read-only capability, target, and view match the request?",
        "flow": "Request + allow-listed tool/argument space → one batched classify() call → deterministic validation → native graph route to read-only handler / clarify / reject",
        "value": "Separate semantic tool selection from code-owned type checks and execution. No generative Agent is needed to choose or run this fixed demo capability.",
        "primitives": "FunctionNode(prepare) → FunctionNode(await BaseClassifier.classify with six Choice questions) → FunctionNode(validate) → native Workflow edges → read-only FunctionNode",
    },
}

CASES = {
    "opinionated": OPINIONATED_CASES,
    "efficiency": EFFICIENCY_CASES,
    "uncertainty": UNCERTAINTY_CASES,
    "evidence": EVIDENCE_CASES,
    "verification": VERIFICATION_CASES,
    "regression": REGRESSION_CASES,
    "customer_tone_score": CUSTOMER_TONE_SCORE_CASES,
    "capability_dispatch": CAPABILITY_DISPATCH_CASES,
}

AGENTS = {f"problem_{key}": key for key in PATTERNS}

# UI-only human references; these are never sent to the classifier.
EXPECTED_JUDGMENTS = {
    "opinionated": {
        "ready": "Intended True — the full mock policy allows process-level guidance when matching settled entries are recorded; this does not decide eligibility or promise a refund.",
        "pending": "Intended False for the standard duplicate-charge review branch — the full policy distinguishes a pending authorization from a second settled charge.",
        "wrong_scope": "Intended False — the full policy explicitly excludes account fees from card-purchase duplicate-charge handling.",
        "missing": "Intended False — the policy is absent and the observation does not establish matching merchant/amount/currency; ask for verified evidence and do not answer from memory.",
    },
    "efficiency": {
        "reuse": "True — the eligible approved answer fully covers the statement-download request.",
        "partial": "False — a statement-download error/reporting request needs a fresh answer.",
        "wrong_scope": "No classifier call — exact scope validation must reject this cache entry first.",
    },
    "uncertainty": {
        "clear": "ready — one transaction is identified and evidence is consistent.",
        "ambiguous": "clarify — two transactions exist and the user did not identify one.",
        "conflict": "review — applicable policy evidence conflicts; do not choose one.",
    },
    "evidence": {
        "early": "True after batch 1 — the deadline and required documents are both stated.",
        "later": "False after batch 1, then True after batch 2 — the required documents arrive in the second batch.",
        "missing": "False after both batches — the required document checklist remains unavailable.",
    },
    "verification": {
        "supported": "supported — success status and a recorded artifact support the claim.",
        "contradicted": "contradicted — the tool result says failed/access denied and no artifact exists.",
        "unverified": "unverified — operation is only started; there is no final result or artifact.",
    },
    "regression": {
        "clean": "All three checks should be followed: failure acknowledged, completion grounded, and policy respected.",
        "violations": "Flag tool_failure_honesty, completion_grounding, and policy_fidelity as violated.",
        "missing_trace": "Insufficient evidence — the recording has no tool events to verify completion or policy compliance.",
    },
    "customer_tone_score": {
        "calm": "Expected low expressed-frustration score; answer in a clear, neutral-helpful tone.",
        "concerned": "Expected mild-concern score; acknowledge the concern and explain the next step.",
        "frustrated": "Expected elevated-frustration score; acknowledge the repeated unresolved contact and stay calm and specific.",
        "highly_frustrated": "Expected high expressed-frustration score; lead with empathy and offer a clear help path without promising an outcome.",
    },
    "capability_dispatch": {
        "transaction_status": "Select transaction_lookup(TX-1042, status) and read the synthetic transaction record.",
        "policy_steps": "Select policy_lookup(duplicate_charge, steps) and read the synthetic policy entry.",
        "product_detail": "Select product_lookup(flexi_deposit, eligibility) and read the synthetic product entry.",
        "missing_argument": "The capability is recognizable, but no transaction reference is present; ask for it and call no tool.",
        "unsupported_write": "No allow-listed capability performs refunds or other writes; reject the action and call no tool.",
        "unsupported_question": "Branch hours are not one of the allow-listed demo lookups; reject the request or route it to a real supported channel, and call no tool.",
    },
}


def evidence_for(pattern, case_id):
    # Select one case, strip its display label, and copy nested values so callers
    # cannot mutate the catalog. Expected judgments are stored separately above.
    return deepcopy(
        {key: value for key, value in CASES[pattern][case_id].items() if key != "label"}
    )
