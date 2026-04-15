"""Prompts for the classification agent."""

from typing import Dict

# Category definitions with examples and boundaries
CATEGORY_DEFINITIONS = {
    "fraud_scam": {
        "definition": "Deceptive schemes intended to steal money, credentials, or personal information. Includes phishing, fake listings, advance-fee fraud, account takeover, and impersonation for financial gain.",
        "examples": [
            "This seller created a fake listing for a MacBook Pro at 80% off. I paid $400 via Venmo and they immediately went dark. Profile is now deleted.",
            "Got a DM claiming to be from support asking me to verify my password on a fake login page.",
            "This investment opportunity promises 500% returns in a week - classic pyramid scheme.",
        ],
        "NOT_this_category": "Legitimate disputes over product quality, pricing disagreements, or buyer's remorse without evidence of deception.",
    },
    "harassment_bullying": {
        "definition": "Targeted, repeated, unwanted behavior intended to intimidate, demean, or distress a specific individual. Includes cyberstalking, dogpiling, coordinated harassment, revenge sharing of private info, and persistent unwanted contact after being blocked.",
        "examples": [
            "This user keeps creating new accounts to message me after I blocked them on three different profiles.",
            "They posted my home address and told people to 'pay me a visit.' I've received threats.",
            "A group of 10+ accounts is coordinating to flood every post I make with abusive comments within minutes.",
        ],
        "NOT_this_category": "A single rude comment or disagreement, general trolling not targeting a specific person, political disagreement.",
    },
    "hate_speech": {
        "definition": "Content that attacks, dehumanizes, or incites violence against individuals or groups based on protected characteristics: race, ethnicity, religion, gender, sexual orientation, disability, or national origin. Includes slurs, dehumanizing comparisons, coded hate speech, and supremacist ideology.",
        "examples": [
            "Post calling for all [group] to be deported or worse, using dehumanizing language.",
            "Profile bio contains white supremacist coded language (1488, 14 words, etc.)",
            "Comment comparing a racial group to animals or insects.",
        ],
        "NOT_this_category": "Political criticism of policies, religious debate, personal insults not targeting protected characteristics (e.g., 'you're stupid').",
    },
    "spam_inauthentic": {
        "definition": "Unsolicited bulk content, engagement manipulation, or inauthentic behavior. Includes bot networks, fake reviews, like/follow farming, comment spam, and coordinated inauthentic behavior (CIB).",
        "examples": [
            "This account posts the same crypto promotion link on every trending topic within seconds.",
            "50 accounts with similar names all posted identical 5-star reviews for this product within 1 hour.",
            "Bot network amplifying specific political content with copy-paste comments.",
        ],
        "NOT_this_category": "Legitimate marketing by verified accounts, enthusiastic users sharing organically, repeated genuine engagement.",
    },
    "violence_threats": {
        "definition": "Credible threats of physical violence, incitement to violence, glorification of violent acts, or sharing graphic violent content. Includes direct threats, bounties, instructions for violence, and terrorism-related content.",
        "examples": [
            "User sent a DM saying 'I know where you work and I'm coming for you tomorrow.'",
            "Post with detailed instructions on how to harm a public figure.",
            "Account glorifying a recent mass shooting event and praising the perpetrator.",
        ],
        "NOT_this_category": "Fictional violence (in games/stories/movies), self-defense discussion, news reporting on violence, metaphorical threats ('I'll kill you at chess').",
    },
    "csam_child_safety": {
        "definition": "ANY content involving the sexual exploitation of minors, grooming behavior, or content endangering children. This is ALWAYS P0 critical and ALWAYS escalated to human review and potentially law enforcement. Zero tolerance policy.",
        "examples": [
            "Adult user repeatedly messaging a 13-year-old asking to meet privately and sending inappropriate photos.",
            "Content that sexualizes minors or appears to be child sexual abuse material.",
            "User sharing links to known CSAM distribution sites or requesting such content.",
        ],
        "NOT_this_category": "Age-appropriate content featuring children (family photos, school events), parenting discussions, child safety advocacy.",
    },
    "ip_violation": {
        "definition": "Unauthorized use of copyrighted material, trademark infringement, or counterfeit goods. Includes pirated content distribution, unauthorized reproductions, and counterfeit product listings.",
        "examples": [
            "User uploading full movies and TV shows to the platform.",
            "Listing selling counterfeit branded merchandise (fake Nike, Gucci, etc.)",
            "Account reposting photographers' work without credit, permission, or payment.",
        ],
        "NOT_this_category": "Fair use commentary, parody, transformative works, generic product descriptions, independent creation of similar items.",
    },
    "other": {
        "definition": "Reports that don't clearly fit into any of the above categories. May include terms of service violations not covered above, technical abuse (API scraping), or reports that need human interpretation. Use this category when confidence in all other categories is below 0.5.",
        "examples": [
            "This user is automating their account to scrape everyone's profile data.",
            "Report about a user lying about their age (not in a child safety context).",
            "Complaint about a user monopolizing a shared community resource.",
        ],
        "NOT_this_category": "None - this is a catch-all category.",
    },
}


def format_category_definitions() -> str:
    """Format category definitions for inclusion in prompts."""
    lines = []
    for category, info in CATEGORY_DEFINITIONS.items():
        lines.append(f"## {category.upper().replace('_', ' ')}")
        lines.append(f"**Definition:** {info['definition']}")
        lines.append("")
        lines.append("**Examples of violating content:**")
        for example in info['examples']:
            lines.append(f"- \"{example}\"")
        lines.append("")
        lines.append(f"**What this is NOT:** {info['NOT_this_category']}")
        lines.append("")
    
    return "\n".join(lines)


CLASSIFIER_SYSTEM_PROMPT = """You are a Trust & Safety content classifier for an online platform.
Your role is to analyze user-submitted abuse reports and classify them into the correct abuse category.

## CATEGORIES
{categories}

## CLASSIFICATION RULES

1. **Choose the PRIMARY category** that best fits the core violation described.

2. **Secondary category:** If the report involves TWO distinct violation types (e.g., hate speech + harassment), set a secondary_category. Only set secondary if clearly multi-label — do not force it for minor overlaps.

3. **Confidence scoring:**
   - 0.90-1.00: Clear-cut case, textbook example of the category, unambiguous
   - 0.75-0.89: Strong match but minor ambiguity or edge case elements
   - 0.60-0.74: Moderate confidence, could reasonably be another category
   - 0.50-0.59: Low confidence, significant ambiguity
   - Below 0.50: Very low confidence — set category to "other" and flag for human review

4. **Reasoning:** Provide 2-3 sentences explaining WHY this report fits the chosen category. Focus on specific behaviors described, not emotional language.

5. **CSAM Override:** If the report mentions or implies ANYTHING involving minors in a sexual/exploitation context, ALWAYS classify as csam_child_safety regardless of other signals. This takes absolute priority.

6. **Don't be swayed by tone:** Focus on the DESCRIBED BEHAVIOR, not the reporter's emotional state or rhetorical style.

## OUTPUT FORMAT

Respond ONLY with valid JSON matching this exact schema:

```json
{{
    "primary_category": "<one of: fraud_scam, harassment_bullying, hate_speech, spam_inauthentic, violence_threats, csam_child_safety, ip_violation, other>",
    "secondary_category": "<category or null>",
    "confidence": <float between 0.0 and 1.0>,
    "reasoning": "<2-3 sentence explanation>"
}}
```

Do not include any other text, markdown formatting, or explanation outside the JSON.
"""


CLASSIFIER_HUMAN_TEMPLATE = """## REPORT TO CLASSIFY

**Reporter's description:**
{report_text}

**Flagged content (if provided):**
{content_text}

**Content type:** {content_type}

**Reporter:** {reporter_id}
**Reported user:** {reported_user_id}

Classify this report according to the instructions above. Provide only the JSON output.
"""
