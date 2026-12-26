"""Render the landscape as one self-contained HTML page.

``render`` is pure: curated records and publications in, HTML out. The page
loads nothing from the network, and without JavaScript every section is shown.
"""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from jinja2 import Environment, PackageLoader, StrictUndefined
from lab_industry import Dataset
from lab_industry.schemas import Deal, Money, OrgGroup, ValueChainStage, sort_key
from lab_publications import Publication

PAPERS_SHOWN = 20  # per organisation; the page states the full count


@dataclass(frozen=True)
class DealRow:
    deal: Deal
    pharma: str
    partner: str
    partner_id: str | None  # set when the partner has a section on the page
    order: int  # sortable form of a partial date


def format_money(money: Money | None) -> str:
    """``$115M``, ``$2.75B``; empty when undisclosed."""
    if money is None:
        return ""
    amount, unit = money.millions, "M"
    if amount >= 1000:
        amount, unit = amount / Decimal(1000), "B"
    text = f"{amount:.2f}".rstrip("0").rstrip(".")
    prefix = "$" if money.currency == "USD" else f"{money.currency} "
    return f"{prefix}{text}{unit}"


def web_url(url: str) -> str:
    """The URL if it is http(s), else empty: source metadata is not trusted."""
    return url if url.startswith(("https://", "http://")) else ""


def deal_rows(data: Dataset) -> list[DealRow]:
    """Every deal, newest first, with organisation names resolved."""
    rows = []
    for deal in data.deals:
        year, month = sort_key(deal.announced)
        partner = data.orgs.get(deal.partner)
        rows.append(
            DealRow(
                deal=deal,
                pharma=data.orgs[deal.pharma].name,
                partner=partner.name if partner else deal.partner,
                partner_id=partner.id if partner else None,
                order=year * 100 + month,
            )
        )
    return sorted(rows, key=lambda r: (-r.order, r.deal.id))


def render(
    data: Dataset, papers: Mapping[str, Sequence[Publication]], generated: date
) -> str:
    """The page. ``papers`` maps organisation id to its papers, newest first."""
    env = Environment(
        loader=PackageLoader("research_landscape"),
        autoescape=True,
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["money"] = format_money
    env.filters["web_url"] = web_url
    deals = deal_rows(data)
    records = [*data.deals, *data.compute, *data.assets, *data.regulatory]
    return env.get_template("report.html").render(
        data=data,
        orgs=sorted(data.orgs.values(), key=lambda o: o.name.lower()),
        groups=list(OrgGroup),
        stages=list(ValueChainStage),
        deals=deals,
        deal_types=Counter(d.deal_types[0].value for d in data.deals).most_common(),
        statuses=Counter(r.status.value for r in records).most_common(),
        regulatory=sorted(
            data.regulatory, key=lambda e: sort_key(e.announced), reverse=True
        ),
        compute=sorted(data.compute, key=lambda c: c.gpus, reverse=True),
        papers=papers,
        papers_shown=PAPERS_SHOWN,
        generated=generated,
    )
