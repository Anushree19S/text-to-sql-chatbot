
import re


class IntentController:
    """Rule-based gatekeeper for Query Studio messages."""

    GREETING_PATTERNS = (
        r"^(hi|hello|hey|hiya|howdy)[!.,\s]*$",
        r"^(good morning|good afternoon|good evening)[!.,\s]*$",
    )

    THANKS_PATTERNS = (
        r"\bthank\s*you\b",
        r"\bthanks?\b",
        r"\bthx\b",
        r"\bty\b",
        r"\bmuch appreciated\b",
        r"\bi appreciate it\b",
    )

    ACKNOWLEDGEMENT_PATTERNS = (
        r"^(oh+\s*)?(great|awesome|amazing|nice|perfect|excellent|cool|brilliant|good|lovely)[!.,\s]*$",
        r"^(got it|understood|that helps|makes sense|sounds good|sure|okay|ok|alright|nothing|no thanks)[!.,\s]*$",
        r"^(yes|yeah|yep|yup|nope|no)[!.,\s]*$",
    )

    GENERAL_PATTERNS = (
        r"\bhow are you\b",
        r"\bhow are things\b",
        r"\bwho are you\b",
        r"\bwhat can you do\b",
        r"\bwhat do you do\b",
        r"\bhow do i use you\b",
        r"\bhelp\b",
        r"\bwhat is query studio\b",
        r"\bwhat is this (app|application|tool)\b",
    )

    DATABASE_TERMS = {
        "customer", "customers", "customer_id", "customer_name",
        "product", "products", "product_id", "product_name",
        "order", "orders", "order_id", "order_item", "order_items",
        "item", "items", "sales", "revenue", "spending", "spent",
        "purchase", "purchases", "amount", "total_amount",
        "order_value", "average_order_value", "city", "cities",
        "category", "categories", "stock", "stock_quantity",
        "price", "prices", "quantity", "quantities", "status",
        "processing", "shipped", "delivered", "cancelled",
        "registration", "registration_date", "order_date", "email",
        "unit_price",
    }

    CONTEXTUAL_FOLLOW_UP_PATTERNS = (
        r"^show\s+only\s+(?:the\s+)?top\s+\d+\b",
        r"^(?:break|break\s+it\s+down|breakdown)\s+(?:it\s+down\s+)?(?:by|into)\s+.+",
    )

    FILTER_CHANGE_FOLLOW_UP_PATTERNS = (
        r"^what\s+about\s+.+",
        r"\b(?:instead|rather than|change|switch|filter)\b",
    )

    @classmethod
    def is_contextual_follow_up(cls, message: str) -> bool:
        """Recognize context-free follow-up forms with clear database intent.

        ``what about X`` is resolved by the chatbot against query and schema
        context because that wording alone cannot distinguish data from an
        unrelated topic.
        """

        normalized = re.sub(r"\s+", " ", (message or "").lower().strip())
        normalized = re.sub(r"[!?.,]+$", "", normalized)
        return any(
            re.search(pattern, normalized)
            for pattern in cls.CONTEXTUAL_FOLLOW_UP_PATTERNS
        )

    @classmethod
    def is_filter_change_follow_up(cls, message: str) -> bool:
        """Whether a follow-up clearly changes a filter or condition."""

        normalized = re.sub(r"\s+", " ", (message or "").lower().strip())
        normalized = re.sub(r"[!?.,]+$", "", normalized)
        return any(
            re.search(pattern, normalized)
            for pattern in cls.FILTER_CHANGE_FOLLOW_UP_PATTERNS
        )

    def classify(self, message: str) -> str:
        if not message or not message.strip():
            return "UNCLEAR"

        normalized = re.sub(
            r"\s+", " ", message.lower().strip()
        )
        normalized = re.sub(r"[!?.,]+$", "", normalized)

        if any(
            re.fullmatch(pattern, normalized)
            for pattern in self.GREETING_PATTERNS
        ):
            return "GREETING"

        if any(
            re.search(pattern, normalized)
            for pattern in self.THANKS_PATTERNS
        ):
            return "THANKS"

        if any(
            re.fullmatch(pattern, normalized)
            for pattern in self.ACKNOWLEDGEMENT_PATTERNS
        ):
            return "ACKNOWLEDGEMENT"

        if any(
            re.search(pattern, normalized)
            for pattern in self.GENERAL_PATTERNS
        ):
            return "GENERAL_CONVERSATION"

        words = set(re.findall(r"[a-z_]+", normalized))

        if words & self.DATABASE_TERMS:
            return "DATABASE_QUERY"

        if len(words) <= 3 or normalized in {
            "show me", "give me", "find it"
        }:
            return "UNCLEAR"

        return "OUT_OF_SCOPE"

    def respond(self, intent: str) -> str | None:
        """Fallback responses if Groq is unavailable."""

        fallback_responses = {
            "GREETING": (
                "Hello! I'm Query Studio, your data assistant. "
                "What would you like to explore in your ecommerce data?"
            ),
            "THANKS": "You're welcome! Happy to help.",
            "ACKNOWLEDGEMENT": (
                "Got it! What would you like to explore next?"
            ),
            "GENERAL_CONVERSATION": (
                "I'm Query Studio, an AI data assistant. I can help you "
                "explore customers, products, orders, sales and stock "
                "in the ecommerce database."
            ),
            "OUT_OF_SCOPE": (
                "I can help with questions about the ecommerce database, "
                "but not unrelated topics. Try asking about customers, "
                "products, orders or sales."
            ),
            "UNCLEAR": (
                "Could you tell me a little more? I can help explore "
                "customers, products, orders, sales and stock."
            ),
        }

        return fallback_responses.get(intent)
