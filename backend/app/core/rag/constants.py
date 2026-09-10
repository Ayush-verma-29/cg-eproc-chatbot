# backend/app/core/rag/constants.py
import re

STOPWORDS = {
    "what", "is", "the", "are", "on", "for", "in", "of", "to", "a", "an", "and", "by",
    "according", "about", "how", "does", "regulate", "when", "should", "be", "held",
    "rules", "rule", "clause", "guidelines", "guideline", "manual", "policy", "say",
    "transparency", "having", "with", "from", "that", "this", "these", "those", "under",
    "rules/sections", "related", "document", "documents", "reference"
}

# Domain Centroid Definitions
DOMAIN_PORTAL_OPERATIONS = "PORTAL_OPERATIONS"
DOMAIN_CG_STATE_RULES = "CG_STATE_RULES"
DOMAIN_CENTRAL_GFR_RULES = "CENTRAL_GFR_RULES"

DOMAIN_PROTOTYPE_TEXTS = {
    DOMAIN_PORTAL_OPERATIONS: [
        "CHiPS vendor registration process online enrolment fee 500 DSC class 3 token CRN certificate PAN card step by step login user signup.",
        "Online tender bid submission process price bid technical bid upload documents digital signature certificate verification.",
        "EMD refund process online payment challan RTGS NEFT bank account refund non-L1 bidder L1 TIA contact.",
        "System configuration Edge browser setup Java applet settings preferred system configuration for e-Procurement portal."
    ],
    DOMAIN_CG_STATE_RULES: [
        "Chhattisgarh Bhandar Kray Niyam Store Purchase Rules Rule 4.3.2 Limited Tender 50000 300000 3 Lakh limit Rule 4.3.3 Open Tender above 3 Lakh.",
        "Chhattisgarh State purchase preference local purchase committee LPC sanction authority DFP delegation of financial powers.",
        "Commercial and store purchase rules Chhattisgarh Government tender committee rate contract repeat order inspection penalty."
    ],
    DOMAIN_CENTRAL_GFR_RULES: [
        "General Financial Rules GFR 2017 GFR 2024 Rule 149 mandatory GeM portal procurement Rule 170 Earnest Money Deposit EMD rate 2 percent to 5 percent.",
        "CVC vigilance guidelines anti corruption transparency in tenders Public Works procurement manual for works."
    ]
}

# Domain topics for metadata-driven retrieval
TOPIC_KEYWORDS = {
    "emd": ["emd", "earnest money", "bid security", "security deposit", "bidsecurity"],
    "gfr": ["gfr", "general financial rules", "general financial rule", "rule", "rules", "clause", "chapter"],
    "gem": ["gem", "government e-marketplace", "gem portal", "marketplace", "buyer", "reverse auction"],
    "cvc": ["cvc", "vigilance", "anti corruption", "compliance", "vigilance manual"],
    "registration": [
        "register", "registration", "vendor registration", "supplier registration",
        "sign up", "sign-up", "enrolment", "enrollment", "vendor portal", "seller registration"
    ],
    "dsc": ["dsc", "digital signature", "class ii", "class iii", "certificate"],
    "bid_submission": [
        "bid submission", "submission", "submit bid", "submiss", "submissiom", "submitt",
        "quotation", "tender submission", "bid preparation", "price bid",
        "submit tender", "tender submit", "how to submit tender", "tender jama",
        "निविदा जमा", "बोली जमा", "bid jama"
    ],
    "corrigendum": [
        "corrigendum", "corrigendum issue", "publish corrigendum", "tender amendment",
        "addendum", "date extension", "corrigendum instructions", "शुद्धिपत्र", "संशोधन"
    ],
    "emd_refund": [
        "emd refund", "refund process", "refund of emd", "online refund",
        "challan refund", "refund notice", "unsuccessful bidder refund", "वापस", "रिफंड"
    ],
    "pbg": [
        "performance security", "pbg", "performance bank guarantee",
        "bank guarantee", "security deposit", "rule 171"
    ],
    "short_tender": ["short tender", "short term tender", "notice period", "limited tender"],
    "service_procurement": ["service procurement", "consulting services", "outsourcing", "service", "procurement of services"],
    "msme": ["msme", "mse", "micro and small", "price preference", "l1+15", "l-1"],
    "faq": ["faq", "frequently asked questions", "questions"],
    "store_purchase_rules": [
        "store purchase", "store purchase rule", "cg store", "bhandar kray", "bhandar",
        "cg rules", "cg rule", "chhattisgarh", "छत्तीसगढ़", "भंडार क्रय",
        "projector", "laptop", "ac", "air conditioner", "furniture",
        "computer", "printer", "vehicle", "equipment",
        "committee", "limited tender", "open tender", "single tender", "direct purchase",
        "local purchase", "lpc", "lpc committee", "rate contract",
        "repeat order", "inspection", "payment", "penalty", "preference",
        "startup", "sc st", "obc", "handicraft", "handloom",
        "क्रय", "खरीद", "निविदा", "सीमा", "सममिति", "भुगतान", "जुर्माना",
    ],
}

TOPIC_BOOSTS = {
    "emd": 25,
    "gfr": 20,
    "gem": 20,
    "cvc": 15,
    "registration": 45,
    "dsc": 15,
    "bid_submission": 20,
    "short_tender": 10,
    "service_procurement": 12,
    "msme": 15,
    "faq": 8,
    "store_purchase_rules": 25,
}

COMMON_QUERY_NORMALIZATIONS = {
    "submissiom": "submission",
    "submisson": "submission",
    "submittion": "submission",
    "submitt": "submit",
    "biding": "bid submission",
    "tander": "tender",
    "tendor": "tender",
    "tenders": "tender",
    "tndr": "tender",
    "limted": "limited tender",
    "lmtd": "limited tender",
    "opn": "open tender",
    "ernest": "earnest money deposit EMD",
    "secruity": "performance security PBG",
    "proprietery": "proprietary article certificate PAC",
    "emc": "emd",
    "bidding": "bid submission",
    "courruption": "corruption",
    "coruption": "corruption",
    "corrupcion": "corruption",
}

_GREETING_PATTERNS = re.compile(
    r'^(?:hi+|hello+|hey+|hii+|helo+|hai+|namaste|namaskar|'
    r'good\s*(?:morning|afternoon|evening|night|day)|'
    r'sup|wassup|howdy|yo+|'
    r'नमस्ते|नमस्कार|हैलो|हेलो|'
    r'thank(?:s| you)+|thx|shukriya|dhanyawad|'
    r'धन्यवाद|शुक्रिया|'
    r'ok|okay|k|ok+|fine|got it|understood|noted|'
    r'bye|goodbye|alvida|'
    r'विदा|अलविदा'
    r')\s*[!?.]*$',
    re.IGNORECASE | re.UNICODE
)

_DOMAIN_KEYWORDS = re.compile(
    r'tender|bid|bidder|bidding|vendor|supplier|procurement|purchase|buying|buy|'
    r'emd|e\.?m\.?d\.?|\u0908\u090f\u092e\u0921\u0940|\u090f\u092e\u0921\u0940|\u0907\u090f\u092e\u0921\u0940|\u090f\s*\u092e\u0921\u0940|'
    r'gfr|g\.?f\.?r\.?|\u091c\u0940\u090f\u092f\u0906\u0930|'
    r'gem|g\.?e\.?m\.?|\u091c\u0947\u092e|\u091c\u0940\u0908\u090f\u092e|'
    r'dsc|d\.?s\.?c\.?|\u0921\u0940\u090f\u0938\u094d\u0938\u0940|\u0921\u0940\s*\u0938\s*\u0938\u0940|'
    r'cvc|c\.?v\.?c\.?|\u0938\u0940\u0935\u0940\u0938\u0940|\u0938\u0940\s*\u0935\u0940\s*\u0938\u0940|'
    r'portal|contract|contractor|subcontract|'
    r'register|registration|enroll|enrolment|empanel|empanelment|'
    r'document|certificate|clause|rule|section|chapter|manual|act|statute|'
    r'payment|challan|bank|guarantee|msme|mse|startup|'
    r'corrigendum|addendum|amendment|auction|'
    r'l1|l2|l3|l-1|l-2|l-3|\u090f\u0932\u0967|\u090f\u0932\u0968|\u090f\u0932\u0969|\u090f\u0932-\u0967|\u090f\u0932-\u0968|\u090f\u0932-\u0969|'
    r'fee|refund|forfeit|earnest|security|deposit',
    re.IGNORECASE | re.UNICODE
)

_CONVERSATIONAL_PATTERNS = re.compile(
    r'\b('
    r'thanks|thank you|okay|ok|got it|understood|noted|fine|great|awesome|'
    r'tell me more|explain|explain again|check again|why|elaborate|clarify|'
    r'step|procedure|process|rule|rules|emd|gem|tender|bid|l1|laptop|laptops|'
    r'what about|how about|what else|is there|can you|details|more info'
    r')\b',
    re.IGNORECASE
)

ANSWER_START_MARKERS = [
    "**Answer:**",
    "**उत्तर:**",
    "Answer:",
    "उत्तर:",
    "Based on the context provided",
    "Based on the provided context",
    "According to the context",
    "According to the provided document",
    "Here is the step-by-step",
    "Here are the details",
    "| Procurement Mode",
    "| Procurement Method",
    "1. ",
    "- ",
    "*"
]

DEFAULT_PROCUREMENT_THRESHOLDS = {
    "direct_purchase_max": 50000,
    "limited_tender_max": 300000,
    "direct_purchase_rule": "Rule 3.1.1",
    "limited_tender_rule": "Rule 4.3.2",
    "open_tender_rule": "Rule 4.3.3"
}

DOCUMENT_ALIASES = {
    "store_purchase_cg": "store purchase rule cg hindi.pdf",
    "gfr_english": "FInal_GFR_upto_31_07_2024.pdf",
    "gfr_hindi": "hindi_general_financial_rules_2017.pdf"
}

