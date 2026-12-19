from __future__ import annotations

import os
import re
from typing import Any

from .settings import OPENAI_API_KEY, OPENAI_MODEL
from .memory import similar_memory


# Style distilled from the completed appeal examples supplied for:
# - Chai Teed Khiong
# - Leow Yong Peng
# - Lim Seok Hoon, Eugenia
# - Raj Kumari Rai
# The appeal should NOT be a scorecard summary. It should answer each observation
# with acknowledgement, explanation, suitability/impact rationale, and rectification.
APPEAL_STYLE_GUIDE = """
Preferred Appeal Justification style:
- Write observation-by-observation, starting exactly with "Observation 1:", "Observation 2:", etc.
- Do not write a broad introduction or conclusion unless absolutely necessary.
- Do not simply repeat or summarise the scorecard observation.
- For each observation, include:
  1) a short restatement of the issue in plain English;
  2) "We acknowledge..." where there was a documentation/calculation/disclosure issue;
  3) the original intention/rationale based on the TFP, where supported;
  4) why the issue is documentation/rectification in nature and did not affect the recommendation rationale, where supportable;
  5) what will be corrected/reviewed in the Client Review Form.
- Use professional appeal language similar to:
  "This was an administrative oversight during documentation and did not affect the financial assessment conducted with the client."
  "The intention was to explain the flexibility available under the Investment-Linked Policy and not to suggest..."
  "The illustration was intended solely to demonstrate a possible retirement income scenario and was not intended to represent guaranteed returns."
  "The recommendation was for a single fund... The reference to a portfolio was intended to describe the diversified underlying investments held within the fund itself."
  "Given the client's age and retirement objective, a balanced income strategy was considered more appropriate despite the client's Moderately Aggressive risk profile."
- Do not draft or fill the Appeal Outcome section.
""".strip()


def _lower(obs: str) -> str:
    return obs.lower()


def _obs_number(obs: str) -> str:
    m = re.search(r"OBSERVATION\s+(\d+)", obs, re.I)
    return m.group(1) if m else ""


def _obs_heading(obs: str, issue: str) -> str:
    num = _obs_number(obs)
    return f"Observation {num}: {issue}" if num else issue


def _get_tfp(case: dict[str, Any]) -> dict[str, Any]:
    return case.get("tfp_summary") or {}


def _is_ilp(case: dict[str, Any]) -> bool:
    plan = f"{case.get('plan_name','')} {(_get_tfp(case).get('product') or '')}".lower()
    return "investready" in plan or "ilp" in plan or "investment-linked" in plan


def _age_phrase(case: dict[str, Any]) -> str:
    age = (_get_tfp(case).get("age") or "").strip()
    if age:
        return f"Given the client's age of {age} and retirement objective"
    return "Given the client's retirement objective"


def _fund_name(case: dict[str, Any]) -> str:
    tfp = _get_tfp(case)
    return tfp.get("fund") or "the Manulife Global Fund - Global Multi-Asset Diversified Income Fund AA (SGD Hedged)"


def _risk_name(case: dict[str, Any]) -> str:
    return _get_tfp(case).get("risk_profile") or "Moderately Aggressive"


def _objective_phrase(case: dict[str, Any]) -> str:
    trail = (_get_tfp(case).get("business_trail") or "").lower()
    if "retirement" in trail:
        return "retirement planning and sustainable retirement income"
    return "the client's documented financial objective"


def _appeal_response(obs: str, case: dict[str, Any]) -> str:
    """Appeal wording in the style of the completed examples."""
    o = _lower(obs)
    plan = case.get("plan_name") or _get_tfp(case).get("product") or "the recommended plan"
    fund = _fund_name(case)
    risk = _risk_name(case)
    objective = _objective_phrase(case)

    # Cashflow / net asset / assets & liabilities.
    if ("cashflow" in o or "cash flow" in o or "net asset" in o or "assets" in o and "liabilities" in o) and ("incorrect" in o or "not calculated" in o or "calculated incorrectly" in o):
        issue = "Cash Flow and Net Asset Position were not calculated correctly." if "net asset" in o else "Cash Flow was calculated incorrectly."
        if "not calculated" in o:
            issue = "Cash Flow and Net Asset Position were not calculated."
        return "\n".join([
            _obs_heading(obs, issue),
            "We acknowledge that although the client had elected to include Cash Flow and/or Assets and Liabilities in the Needs Analysis, the relevant cash flow and net asset figures were not documented correctly in the TFP.",
            "This was an administrative or computational error in the documentation and did not affect the rationale behind the recommendation.",
            "The recommendation was made after considering the client's declared financial information, affordability, retirement objective and available assets/savings. The calculation will be corrected and documented in the Client Review Form.",
        ])

    # Budget incomplete.
    if "budget" in o and "incomplete" in o:
        return "\n".join([
            _obs_heading(obs, "The Budget section is incomplete in the Financial Profile section of the TFP."),
            "We acknowledge that the Budget section in the Financial Profile of the TFP was inadvertently left incomplete.",
            "This was an administrative oversight during documentation and did not affect the financial assessment conducted with the client.",
            "Prior to making the recommendation, the client's affordability, financial commitments and intended budget were discussed and assessed to ensure that the recommended plan was within the client's financial means. The Budget section will be completed and reviewed with the client in the Client Review Form.",
        ])

    # Policy term omitted.
    if "policy term" in o and "omitted" in o:
        return "\n".join([
            _obs_heading(obs, "The policy term of the recommended policy was omitted in the Special Disclosure Form."),
            "We acknowledge that the policy term was inadvertently omitted from the Special Disclosure Form.",
            "This was a documentation omission and was not intended to withhold information from the client.",
            "The recommendation and product explanation were based on the actual product features, including the policy duration. The omission did not affect the suitability of the recommendation or the client's understanding of the product. The Special Disclosure Form will be corrected and reviewed with the client.",
        ])

    # Premium term wrong / 38 years / 10 years / 3-year flexibility / sustainability.
    if "premium term" in o or "premium payment term" in o or "3 years" in o or "flexibility" in o or "ongoing charges" in o or "surrender value" in o or "terminated" in o:
        wrong_term = "38 years" in o and "10 years" in o
        lines = []
        if wrong_term:
            lines += [
                _obs_heading(obs, "The premium payment term / premium flexibility was not documented clearly."),
                "We acknowledge that the written documentation may not have accurately reflected the contractual premium payment term of the policy.",
                "The intention was to explain the flexibility of an Investment-Linked Policy, whereby the client may choose to cease, reduce or vary premium contributions after the intended funding period, subject to the policy maintaining sufficient account value to cover ongoing insurance charges and policy charges.",
                "It was never intended to imply that the contractual premium payment term had been changed or that the policy could be maintained indefinitely without sufficient policy value.",
            ]
        else:
            lines += [
                _obs_heading(obs, "Insufficient disclosure regarding premium flexibility and sustainability of the policy."),
                "We acknowledge that the written BOR and/or Client Review Form did not sufficiently document the sustainability risk associated with paying only three years of premiums or reducing future contributions.",
                "The intention was to explain the flexibility available under the Investment-Linked Policy and not to suggest that the policy could be maintained indefinitely without sufficient policy value.",
            ]
        lines.append("The client will be informed and the documentation will be rectified to state clearly that ongoing charges, including cost of insurance and policy charges, will continue to be deducted. If the account value is insufficient to maintain the policy, the policy may lapse and further contributions or top-ups may be required.")
        return "\n".join(lines)

    # Dividend yield / generated income / source of data.
    if "projected dividend" in o or "dividend yield" in o or "source of the data" in o or "expected to generate" in o or "quantum" in o:
        return "\n".join([
            _obs_heading(obs, "Projected dividend yield / retirement income illustration was not sufficiently sourced."),
            "The illustration was intended solely to demonstrate a possible retirement income scenario and was not intended to represent guaranteed returns or guaranteed future distributions.",
            "We acknowledge that the source and assumptions supporting the illustrated dividend yield should have been explicitly documented.",
            "The illustration was derived based on fund distribution assumptions or available fund information and was used only as an example of potential income generation. We agree that the wording could unintentionally create an expectation of guaranteed retirement income and will be clarified in the Client Review Form.",
        ])

    # Portfolio but one fund.
    if "portfolio" in o and "single fund" in o:
        return "\n".join([
            _obs_heading(obs, "BOR referred to a portfolio of dividend-generating funds although only one fund was recommended."),
            "We acknowledge that the wording used in the BOR was imprecise.",
            f"The recommendation was for a single fund, namely {fund}.",
            "The use of the word \"portfolio\" was intended to describe the underlying diversified investment portfolio managed within the fund itself, as the fund invests across multiple asset classes and securities. Nevertheless, we agree that this wording may create the impression that multiple funds were recommended. The wording will be amended to refer to a single diversified dividend-generating underlying ILP sub-fund.",
        ])

    # Risk profile / balanced fund / lower risk disclaimer.
    if "risk profile" in o or "balanced fund" in o or "lower risk" in o or "moderately aggressive" in o:
        return "\n".join([
            _obs_heading(obs, "Client's risk profile was higher than the selected Balanced fund risk classification and the disclaimer was not documented."),
            f"The client's documented risk profile is {risk}.",
            f"The recommendation of {fund} was intentional because the client's primary financial priority was {objective} rather than aggressive capital appreciation.",
            "The selected balanced income strategy was chosen to provide diversified exposure across multiple asset classes, generate potential income and reduce volatility compared with a pure equity strategy.",
            f"{_age_phrase(case)}, this was considered appropriate notwithstanding the client's higher risk capacity. We acknowledge that a written disclaimer explaining that selecting a lower-risk fund may result in lower potential returns and may not meet the client's financial objectives should have been included, and this will be rectified in the Client Review Form.",
        ])

    # Bank deposit / CPF comparison.
    if "bank deposit" in o or "bank deposits" in o or "fixed deposit" in o or "cpf" in o or "traditional returns" in o or "outdo" in o:
        return "\n".join([
            _obs_heading(obs, "Comparison with bank deposits / CPF may create misleading expectations."),
            "We acknowledge that the wording may be interpreted as an inappropriate comparison between fundamentally different financial products.",
            "The intention was not to compare the recommended ILP directly with bank deposits, fixed deposits or CPF products, but rather to explain the client's objective of seeking potentially higher long-term returns through market participation while enjoying insurance protection.",
            "The wording will be removed or amended to make clear that the ILP is subject to investment risk, market fluctuation and non-guaranteed returns, and is not comparable to deposits or CPF savings.",
        ])

    if "death benefit" in o and "capital" in o:
        return "\n".join([
            _obs_heading(obs, "Death benefit wording may have been interpreted as capital protection."),
            "We acknowledge that the wording should have been clearer to avoid any impression that the investment value is capital guaranteed.",
            "The intention was to describe the insurance death benefit feature and not to represent that the investment portion is capital protected.",
            "The documentation will be corrected to state clearly that the policy value is subject to investment risk and market fluctuation, while the death benefit is an insurance benefit payable upon death according to the policy terms.",
        ])

    return "\n".join([
        _obs_heading(obs, "Documentation / disclosure matter to be rectified."),
        "We acknowledge the observation and will rectify the documentation through a Client Review Form and supporting documents.",
        "The client will be informed of the corrected wording, relevant product terms, key risks, limitations, costs and charges, and the basis of the recommendation.",
        "The rectification is intended to ensure the written record accurately reflects the advice and product explanation provided to the client.",
    ])


def _crf_response(obs: str, case: dict[str, Any]) -> str:
    """Client Review Form wording from client acknowledgement perspective."""
    o = _lower(obs)
    plan = case.get("plan_name") or _get_tfp(case).get("product") or "the recommended plan"
    fund = _fund_name(case)

    if ("cashflow" in o or "cash flow" in o or "net asset" in o or "assets" in o and "liabilities" in o) and ("incorrect" in o or "not calculated" in o or "calculated incorrectly" in o):
        return "I acknowledge that the cash flow and/or net asset position in my TFP was not documented correctly. The corrected figures have been explained to me. I understand that the correction is documentary in nature and that the recommendation was made after considering my declared financial position, affordability, retirement objective and available assets/savings."

    if "budget" in o and "incomplete" in o:
        return "I acknowledge that the Budget section in my TFP was incomplete and has now been completed/reviewed with me. I confirm that my intended budget, source of funds and affordability were discussed with my Financial Planner before proceeding with the recommendation."

    if "policy term" in o and "omitted" in o:
        return "I acknowledge that the policy term of the recommended policy was omitted from the Special Disclosure Form. The actual policy term and key product features have now been explained to me and the documentation has been corrected/reviewed with me."

    if "premium term" in o or "premium payment term" in o or "3 years" in o or "flexibility" in o or "ongoing charges" in o or "surrender value" in o or "terminated" in o:
        return f"I understand that {plan} is an Investment-Linked Policy and that any premium flexibility does not mean the policy is guaranteed to remain in force after paying only three years of premiums. I understand that ongoing charges, including cost of insurance and policy charges, will continue to be deducted. If the account value is insufficient to maintain the policy, the policy may lapse and I may need to make further contributions or top-ups."

    if "projected dividend" in o or "dividend yield" in o or "source of the data" in o or "expected to generate" in o or "quantum" in o:
        return "I understand that any dividend yield or retirement income illustration shown to me is for illustration only and is not guaranteed. Dividend payouts/distributions may fluctuate, may be reduced or stopped, and past performance or historical distributions are not indicative of, or a guarantee of, future results."

    if "portfolio" in o and "single fund" in o:
        return f"I acknowledge that the recommendation was for a single underlying ILP sub-fund, namely {fund}. I understand that references to a portfolio were intended to refer to the diversified underlying investments within the fund itself and not to multiple funds being recommended."

    if "risk profile" in o or "balanced fund" in o or "lower risk" in o or "moderately aggressive" in o:
        return f"I understand that the selected underlying ILP sub-fund may be of a lower risk classification than my documented risk profile. I understand that choosing a lower-risk balanced fund may result in lower potential returns and may not fully meet my financial objectives. I have chosen to proceed because my priority is retirement income/diversification rather than maximising capital growth."

    if "bank deposit" in o or "bank deposits" in o or "fixed deposit" in o or "cpf" in o or "traditional returns" in o or "outdo" in o:
        return "I understand that the recommended ILP is fundamentally different from bank deposits, fixed deposits and CPF savings. It is subject to investment risk and market fluctuation, and does not provide guaranteed returns or capital guarantees during the policy lifetime."

    return "I acknowledge the documentation/disclosure rectification explained by my Financial Planner. The corrected wording, product terms, key risks, limitations, costs and charges, and basis of recommendation have been reviewed with me."


def built_in_appeal(case: dict[str, Any]) -> str:
    observations = case.get("observations") or []
    if not observations:
        return "[TO CONFIRM] No BSC observations were extracted from the uploaded scorecard."
    return "\n\n".join(_appeal_response(obs, case) for obs in observations)


def built_in_crf(case: dict[str, Any]) -> str:
    tfp = case.get("tfp_summary") or {}
    plan = case.get("plan_name") or tfp.get("product") or "the recommended plan"
    observations = case.get("observations") or []
    parts = [f"I have reviewed the TFP and recommendation for {plan}. The following rectifications have been explained to me by my Financial Planner:"]
    parts.extend(_crf_response(obs, case) for obs in observations)
    return "\n\n".join(parts)


def _prompt(case: dict[str, Any], similar: list[dict[str, Any]]) -> str:
    obs = "\n".join(f"- {o}" for o in case.get("observations", []))
    memory_block = "\n\n".join(
        f"Previous similar case ({m.get('policy_number') or ''}, {m.get('client_name') or ''}):\nAppeal: {m.get('appeal_text') or m.get('corrected_appeal_text') or ''}\nCRF: {m.get('crf_text') or m.get('corrected_crf_text') or ''}\nNotes: {m.get('notes') or ''}"
        for m in similar
    )
    fallback_appeal = built_in_appeal(case)
    fallback_crf = built_in_crf(case)

    return f"""
You are drafting for a Singapore financial advisory BSC appeal. You must create two outputs:
1. Appeal Justification for the BSC Appeal Form.
2. Client Review Form rectification wording from the client's acknowledgement perspective.

{APPEAL_STYLE_GUIDE}

Very important:
- Do NOT merely summarise or rephrase the scorecard observations.
- Do NOT draft generic paragraphs about "the client will be reminded" only.
- Each appeal observation must explain the issue, acknowledge it, explain the intended meaning / recommendation rationale, and state rectification.
- Use "We acknowledge..." for appeal wording.
- Use "I understand / I acknowledge..." for Client Review Form wording.
- Do not invent facts. Use [TO CONFIRM] for missing facts.
- Leave Appeal Outcome blank; do not draft appeal decision wording.
- Avoid using 'projection' except when quoting an observation.
- Do not compare ILP returns to fixed deposits, bank deposits, CPF, or inflation.
- State dividends/yields/payouts are not guaranteed where relevant.
- Include that past performance / historical distribution is not indicative of, or a guarantee of, future results where relevant.
- For ILP flexi-pay cases, disclose ongoing charges, cost of insurance, policy charges, lapse risk and possible top-ups.
- For lower-risk fund versus higher risk profile, disclose that lower-risk funds may generate lower returns and may not meet objectives.
- Say underlying ILP sub-fund, not unit trust, unless it is actually a unit trust.
- If one fund is recommended, do not call it a portfolio.

Case details:
{case}

Observations:
{obs}

Use this as the minimum acceptable draft style if unsure; improve it only by making it more case-specific using the TFP facts:
Appeal example draft:
{fallback_appeal}

CRF example draft:
{fallback_crf}

Relevant prior memory and lessons:
{memory_block}

Return valid JSON only with keys appeal_justification and crf_wording. Do not include markdown.
""".strip()


def ai_draft(case: dict[str, Any]) -> dict[str, str] | None:
    if not OPENAI_API_KEY:
        return None
    try:
        from openai import OpenAI
        import json
        client = OpenAI(api_key=OPENAI_API_KEY)
        sims = similar_memory(case.get("observations") or [])
        model_options = (
            {"reasoning": {"effort": "none"}}
            if OPENAI_MODEL.startswith("gpt-6")
            else {"temperature": 0.05}
        )
        keys = ("appeal_justification", "crf_wording")
        response = client.responses.create(
            model=OPENAI_MODEL,
            input=_prompt(case, sims),
            text={"format": {
                "type": "json_schema",
                "name": "bsc_appeal_draft",
                "strict": True,
                "schema": {
                    "type": "object",
                    "properties": {key: {"type": "string"} for key in keys},
                    "required": list(keys),
                    "additionalProperties": False,
                },
            }},
            **model_options,
        )
        if getattr(response, "status", None) != "completed":
            return None
        data = json.loads(getattr(response, "output_text", "") or "")
        if not isinstance(data, dict) or any(
            not isinstance(data.get(key), str) or not data[key].strip() for key in keys
        ):
            return None
        return {key: data[key].strip() for key in keys}
    except Exception:
        return None


def draft_case(case: dict[str, Any]) -> dict[str, Any]:
    drafted = ai_draft(case)
    if drafted and drafted.get("appeal_justification") and drafted.get("crf_wording"):
        case["drafting_mode"] = "openai_style_guided"
        case.update(drafted)
    else:
        case["drafting_mode"] = "built_in_example_style_rules"
        case["appeal_justification"] = built_in_appeal(case)
        case["crf_wording"] = built_in_crf(case)
    return case
