from __future__ import annotations

import os
from typing import Any

from .settings import OPENAI_API_KEY, OPENAI_MODEL
from .memory import similar_memory


def _lower(obs: str) -> str:
    return obs.lower()


def _obs_number(obs: str) -> str:
    import re
    m = re.search(r"OBSERVATION\s+(\d+)", obs, re.I)
    return m.group(1) if m else ""


def _rule_response(obs: str, case: dict[str, Any]) -> str:
    o = _lower(obs)
    num = _obs_number(obs)
    prefix = f"Observation {num}: " if num else ""
    tfp = case.get("tfp_summary") or {}
    plan = case.get("plan_name") or tfp.get("product") or "the recommended plan"
    risk = tfp.get("risk_profile") or "the client's documented risk profile"
    fund = tfp.get("fund") or "the recommended underlying ILP sub-fund"

    if "cashflow" in o or "cash flow" in o or "net asset" in o or "assets" in o and "liabilities" in o:
        return (prefix + "The cashflow and/or net asset position will be corrected in the TFP and reviewed with the client. "
                "This is a documentation and calculation rectification. The recommendation remains based on the client's stated retirement objective, "
                "available resources, affordability position, and intention to plan using available savings/surplus funds.")

    if "budget section" in o or "budget" in o and "incomplete" in o:
        return (prefix + "The budget section will be completed and reviewed with the client to evidence affordability clearly. "
                "The rectification will document the source of funds, the budget used for the recommendation, and that the client retains sufficient liquidity after implementation.")

    if "policy term" in o and "omitted" in o:
        return (prefix + "The policy term will be inserted into the Special Disclosure Form and reviewed with the client. "
                "The rectification is to ensure the client has a clear record of the policy duration and key product terms before continuing with the recommendation.")

    if "premium term" in o or "premium payment term" in o or "3 years" in o or "flexibility" in o or "ongoing charges" in o or "surrender value" in o or "terminated" in o:
        return (prefix + "The wording will be corrected to avoid implying that the plan is a 3-year premium plan. "
                f"For {plan}, the client will be reminded that it is a regular-premium ILP with a 10 Years Flexi 3 minimum investment period, and that surrender or partial withdrawal charges may apply during the minimum investment period. "
                "The client will also acknowledge that ongoing charges, including cost of insurance, policy charges, administrative charges and fund-related charges, continue throughout the policy term. "
                "If regular premiums are reduced, missed, or paid for only 3 years, the policy may lapse if the account value becomes insufficient to cover deductions, and further contributions or top-ups may be required.")

    if "projected dividend" in o or "dividend yield" in o or "source of the data" in o or "expected to generate" in o:
        return (prefix + "The wording will be rectified to remove any impression of a guaranteed or projected retirement income. "
                "The dividend yield figure, where mentioned, was based on the relevant fund factsheet or historical distribution information available at the point of advice and is for reference only. "
                "Dividend payouts are not guaranteed, may fluctuate, may be reduced or stopped, and may affect the fund's NAV. "
                "Past performance and historical distributions are not indicative of, or a guarantee of, future results. The relevant fund factsheet should be attached as supporting documentation.")

    if "portfolio" in o and "single fund" in o:
        return (prefix + "The wording will be corrected from 'portfolio of dividend-generating funds' to a single dividend-distributing underlying ILP sub-fund. "
                f"The recommendation relates to {fund}, and the rectified documentation will avoid suggesting that multiple funds were recommended.")

    if "risk profile" in o or "lower risk" in o or "balanced fund" in o or "moderately aggressive" in o:
        return (prefix + f"The documentation will be enhanced to state clearly that the recommended underlying sub-fund may be of a lower risk classification than {risk}. "
                "The client will acknowledge that a lower-risk fund may generate lower returns and may not fully meet the stated financial objectives. "
                "The rationale for recommending the fund will be documented as a prudent recommendation based on the client's retirement objective, need for diversification, and preference for a dividend-distributing option, rather than as a mismatch-free recommendation.")

    if "bank deposit" in o or "fixed deposit" in o or "cpf" in o or "traditional returns" in o or "outdo" in o or "beating inflation" in o:
        return (prefix + "The comparison to bank deposits, CPF, fixed deposits, or traditional returns will be removed. "
                "The client will be reminded that an ILP is fundamentally different from deposits or CPF monies, is subject to investment risk and market fluctuation, and does not provide guaranteed returns or capital guarantees during the policy lifetime.")

    if "death benefit" in o and "capital" in o:
        return (prefix + "The wording will be corrected to ensure the death benefit is not described as capital protection or a capital guarantee. "
                "The client will be reminded that the death benefit is an insurance benefit payable upon death and that the investment value of an ILP may fluctuate during the policy lifetime.")

    if "minimum investment period" in o or "mip" in o:
        return (prefix + "The minimum investment period will be corrected and reviewed with the client. "
                "The client will be reminded of the applicable surrender and partial withdrawal charges during the minimum investment period, as well as the ongoing charges and lapse risk if account value is insufficient.")

    return (prefix + "The observation will be rectified through a Client Review Form and supporting documentation. "
            "The client will be informed of the corrected wording, relevant product terms, key risks, limitations, costs and charges, and the basis of the recommendation.")


def built_in_appeal(case: dict[str, Any]) -> str:
    tfp = case.get("tfp_summary") or {}
    observations = case.get("observations") or []
    plan = case.get("plan_name") or tfp.get("product") or "the recommended plan"
    client = case.get("client_name") or "the client"
    risk = tfp.get("risk_profile") or "the client's documented risk profile"
    premium = tfp.get("premium") or "the recommended premium"

    intro = (
        f"I respectfully appeal for the observations for {client} under policy {case.get('policy_number', '')} to be considered as documentation and disclosure rectifications rather than an unsuitable recommendation. "
        f"The recommendation of {plan} was made in the context of the client's stated retirement planning objective, documented financial profile, {risk}, available budget/source of funds, and preference for an investment-linked solution with potential dividend distribution and insurance coverage. "
        "The points raised will be rectified with the client through the Client Review Form and supporting documents."
    )
    responses = [_rule_response(obs, case) for obs in observations]
    conclusion = (
        "The client will be provided with the corrected explanation, including the product term, minimum investment period, premium commitment, ongoing charges, lapse risk, investment risk, and the non-guaranteed nature of dividends and investment returns. "
        "Where relevant, the fund factsheet and product summary will be attached. The documentation will also be amended to avoid misleading comparisons, avoid the word 'projection' in relation to dividends, and refer correctly to the underlying ILP sub-fund rather than a portfolio where only one fund was recommended. "
        "On this basis, I request for the appeal to be favourably considered, as the recommendation rationale remains aligned to the client's objectives and circumstances, with the identified issues capable of rectification through clearer documentation and client acknowledgment."
    )
    return "\n\n".join([intro] + responses + [conclusion])


def built_in_crf(case: dict[str, Any]) -> str:
    tfp = case.get("tfp_summary") or {}
    client = case.get("client_name") or "the client"
    plan = case.get("plan_name") or tfp.get("product") or "the recommended plan"
    observations = case.get("observations") or []

    parts = [
        f"I have reviewed the TFP and recommendation for {plan}. I understand and acknowledge the rectifications explained by my Financial Planner as follows:",
    ]
    for obs in observations:
        parts.append(_rule_response(obs, case))
    parts.append(
        "I understand that investment returns and dividend payouts are not guaranteed, may fluctuate, may be reduced or stopped, and that past performance or historical distributions are not indicative of, or a guarantee of, future results. I also understand that ongoing policy and insurance charges may continue throughout the policy term and that the policy may lapse if the account value is insufficient to cover deductions. The corrected documentation and supporting documents have been reviewed with me."
    )
    return "\n\n".join(parts)


def _prompt(case: dict[str, Any], similar: list[dict[str, Any]]) -> str:
    obs = "\n".join(f"- {o}" for o in case.get("observations", []))
    memory_block = "\n\n".join(
        f"Previous similar case ({m.get('policy_number') or ''}, {m.get('client_name') or ''}):\nAppeal: {m.get('appeal_text') or m.get('corrected_appeal_text') or ''}\nCRF: {m.get('crf_text') or m.get('corrected_crf_text') or ''}\nNotes: {m.get('notes') or ''}"
        for m in similar
    )
    return f"""
You are drafting for a Singapore financial advisory BSC appeal. Create two outputs:
1. Appeal Justification for the BSC Appeal Form.
2. Client Review Form rectification wording from the client's acknowledgement perspective.

Strict rules:
- Do not invent facts. Use [TO CONFIRM] for missing facts.
- Leave Appeal Outcome blank; do not draft appeal decision wording.
- Frame issues as rectifiable documentation/disclosure matters only when facts support it.
- Avoid using 'projection' except when quoting an observation.
- Do not compare ILP returns to fixed deposits, bank deposits, CPF, or inflation.
- State dividends/yields/payouts are not guaranteed where relevant.
- Include that past performance / historical distribution is not indicative of, or a guarantee of, future results where relevant.
- For ILP flexi pay cases, disclose ongoing charges, cost of insurance, policy charges, lapse risk and possible top-ups.
- For lower-risk fund versus higher risk profile, disclose that lower-risk funds may generate lower returns and may not meet objectives.
- Say underlying ILP sub-fund, not unit trust, unless it is actually a unit trust.
- If one fund is recommended, do not call it a portfolio.

Case details:
{case}

Observations:
{obs}

Relevant prior memory and lessons:
{memory_block}

Return concise JSON with keys appeal_justification and crf_wording only.
""".strip()


def ai_draft(case: dict[str, Any]) -> dict[str, str] | None:
    if not OPENAI_API_KEY:
        return None
    try:
        from openai import OpenAI
        import json
        client = OpenAI(api_key=OPENAI_API_KEY)
        sims = similar_memory(case.get("observations") or [])
        response = client.responses.create(
            model=OPENAI_MODEL,
            input=_prompt(case, sims),
            temperature=0.2,
        )
        text = getattr(response, "output_text", "") or ""
        data = json.loads(text[text.find("{"): text.rfind("}") + 1])
        return {
            "appeal_justification": str(data.get("appeal_justification", "")).strip(),
            "crf_wording": str(data.get("crf_wording", "")).strip(),
        }
    except Exception:
        return None


def draft_case(case: dict[str, Any]) -> dict[str, Any]:
    drafted = ai_draft(case)
    if drafted and drafted.get("appeal_justification") and drafted.get("crf_wording"):
        case["drafting_mode"] = "openai_with_memory"
        case.update(drafted)
    else:
        case["drafting_mode"] = "built_in_rules"
        case["appeal_justification"] = built_in_appeal(case)
        case["crf_wording"] = built_in_crf(case)
    return case
