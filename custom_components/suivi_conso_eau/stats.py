"""Agrégats calculés à partir des factures : prix au m³ et totaux par année civile."""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from decimal import Decimal

from .invoice import CENT, Invoice, _key, money

MILLI = Decimal("0.001")


def effective(invoices: list[Invoice]) -> list[Invoice]:
    """Écarte les factures remplacées par une régularisation, pour ne rien compter deux fois."""
    replaced = {_key(i.remplace) for i in invoices if i.remplace}
    return [i for i in invoices if _key(i.numero) not in replaced]


def effective_periods(invoices: list[Invoice]) -> dict[str, tuple[date, date]]:
    """Période retenue pour chaque facture effective, sans jour compté deux fois.

    Une facture peut commencer le jour même où la précédente se termine (le jour du relevé) :
    ce jour appartient alors à la première, la seconde commence le lendemain.
    Chaque compteur est traité séparément : deux compteurs peuvent avoir la même période.
    """
    out: dict[str, tuple[date, date]] = {}
    last_end: dict[str, date] = {}
    for inv in sorted(effective(invoices), key=lambda i: (i.periode_debut, i.periode_fin)):
        meter = _key(inv.compteur)
        start = inv.periode_debut
        previous = last_end.get(meter)
        if previous is not None and start <= previous < inv.periode_fin:
            start = previous + timedelta(days=1)
        out[inv.numero] = (start, inv.periode_fin)
        last_end[meter] = inv.periode_fin if previous is None else max(previous, inv.periode_fin)
    return out


def prix_m3(invoice: Invoice) -> Decimal | None:
    """Prix moyen TTC au m³, abonnement compris, sur le coût réel de la période."""
    if not invoice.volume_m3:
        return None
    return (invoice.gross.ttc / invoice.volume_m3).quantize(CENT)


def _days_by_year(start: date, end: date) -> dict[int, int]:
    out: dict[int, int] = {}
    day = start
    while day <= end:
        year_end = min(end, date(day.year, 12, 31))
        out[day.year] = (year_end - day).days + 1
        day = year_end + timedelta(days=1)
    return out


def has_line_dates(invoice: Invoice) -> bool:
    """Vrai si au moins une ligne porte sa propre période (tarifs différents selon les dates)."""
    return any(ln.debut and ln.fin and ln.fin >= ln.debut for ln in invoice.lines)


def _spread(total: Decimal, days: dict, whole: int, unit: Decimal | None) -> dict:
    """Répartit `total` au prorata des jours ; la dernière période reçoit le reste (somme exacte)."""
    keys = sorted(days)
    out: dict = {}
    given = Decimal(0)
    for key in keys[:-1]:
        share = total * days[key] / whole
        out[key] = share.quantize(unit) if unit == MILLI else money(share)
        given += out[key]
    out[keys[-1]] = total - given
    return out


def _by_line_dates(invoice: Invoice, period: tuple[date, date], splitter):
    """Coût et décomposition par période (année ou mois), chaque ligne étant répartie sur ses propres dates.

    Une ligne sans dates suit la période de la facture. Les factures « virtuelles » ainsi obtenues
    portent la part de chaque ligne ; la dernière période reçoit le reste pour que la somme soit exacte.
    """
    per_line = []
    keys: set = set()
    for ln in invoice.lines:
        a, b = (ln.debut, ln.fin) if ln.debut and ln.fin and ln.fin >= ln.debut else period
        days = splitter(a, b)
        per_line.append((ln, days, sum(days.values())))
        keys |= set(days)
    ordered = sorted(keys)
    cost: dict = {}
    comp: dict = {}
    given_cost = Decimal(0)
    comp_total = invoice.components
    given_comp = {k: Decimal(0) for k in comp_total}
    for key in ordered[:-1]:
        lines = [
            replace(ln, montant_ht=ln.montant_ht * d.get(key, 0) / tot) for ln, d, tot in per_line
        ]
        virtual = replace(invoice, lines=lines)
        cost[key] = virtual.gross.ttc
        comp[key] = dict(virtual.components)
        given_cost += cost[key]
        for k in comp_total:
            given_comp[k] += comp[key][k]
    cost[ordered[-1]] = invoice.gross.ttc - given_cost
    comp[ordered[-1]] = {k: comp_total[k] - given_comp[k] for k in comp_total}
    return cost, comp


def _allocate(invoice: Invoice, period, splitter):
    """Volume (au prorata des jours), coût et décomposition d'une facture par période.

    Volume : toujours au prorata des jours de la période retenue. Coût : selon les dates de chaque ligne
    quand la facture en porte, sinon au prorata des jours.
    """
    period = period or (invoice.periode_debut, invoice.periode_fin)
    days = splitter(*period)
    whole = sum(days.values())
    volume = _spread(invoice.volume_m3 or Decimal(0), days, whole, MILLI)
    if has_line_dates(invoice):
        cost, comp = _by_line_dates(invoice, period, splitter)
    else:
        cost = _spread(invoice.gross.ttc, days, whole, CENT)
        full = invoice.components
        per_key = {k: _spread(v, days, whole, CENT) for k, v in full.items()}
        comp = {key: {k: per_key[k][key] for k in full} for key in days}
    keys = sorted(set(volume) | set(cost))
    zero = {k: Decimal(0) for k in invoice.components}
    return (
        {k: volume.get(k, Decimal(0)) for k in keys},
        {k: cost.get(k, Decimal(0)) for k in keys},
        {k: comp.get(k, dict(zero)) for k in keys},
    )


def prorata_by_year(
    invoice: Invoice, period: tuple[date, date] | None = None
) -> dict[int, tuple[Decimal, Decimal]]:
    """Répartit volume et coût réel d'une facture par année civile."""
    volume, cost, _ = _allocate(invoice, period, _days_by_year)
    return {y: (volume[y], cost[y]) for y in volume}


def _days_by_month(start: date, end: date) -> dict[tuple[int, int], int]:
    out: dict[tuple[int, int], int] = {}
    day = start
    while day <= end:
        last = calendar.monthrange(day.year, day.month)[1]
        month_end = min(end, date(day.year, day.month, last))
        out[(day.year, day.month)] = (month_end - day).days + 1
        day = month_end + timedelta(days=1)
    return out


def prorata_by_month(
    invoice: Invoice, period: tuple[date, date] | None = None
) -> dict[tuple[int, int], tuple[Decimal, Decimal]]:
    """Répartit volume et coût réel d'une facture par mois civil."""
    volume, cost, _ = _allocate(invoice, period, _days_by_month)
    return {m: (volume[m], cost[m]) for m in volume}


def monthly_summary(invoices: list[Invoice]) -> dict[tuple[int, int], tuple[Decimal, Decimal]]:
    """Volume et coût par mois civil, sur les factures effectives."""
    out: dict[tuple[int, int], tuple[Decimal, Decimal]] = {}
    periods = effective_periods(invoices)
    for invoice in effective(invoices):
        for key, (v, c) in prorata_by_month(invoice, periods[invoice.numero]).items():
            old_v, old_c = out.get(key, (Decimal(0), Decimal(0)))
            out[key] = (old_v + v, old_c + c)
    return dict(sorted(out.items()))


def components_by_year(
    invoice: Invoice, period: tuple[date, date] | None = None
) -> dict[int, dict[str, Decimal]]:
    """Répartit la décomposition du coût (rubriques, part fixe, TVA) par année."""
    return _allocate(invoice, period, _days_by_year)[2]


@dataclass
class AnnualTotals:
    volume: Decimal = Decimal(0)
    ttc: Decimal = Decimal(0)
    days_covered: int = 0
    parts: list[dict] = field(default_factory=list)
    estimated: bool = False
    composantes: dict[str, Decimal] = field(default_factory=dict)

    def complete(self, year: int) -> bool:
        return self.days_covered >= (366 if calendar.isleap(year) else 365)

    @property
    def prix_m3(self) -> Decimal | None:
        return (self.ttc / self.volume).quantize(CENT) if self.volume else None


def annual_summary(invoices: list[Invoice]) -> dict[int, AnnualTotals]:
    """Totaux par année civile ; `days_covered` permet de signaler une année incomplète."""
    out: dict[int, AnnualTotals] = {}
    periods = effective_periods(invoices)
    for invoice in effective(invoices):
        period = periods[invoice.numero]
        shares = prorata_by_year(invoice, period)
        days = _days_by_year(*period)
        for year, (volume, cost) in shares.items():
            item = out.setdefault(year, AnnualTotals())
            item.volume += volume
            item.ttc += cost
            item.parts.append(
                {
                    "numero": invoice.numero,
                    "debut": period[0],
                    "fin": period[1],
                    "jours_facture": sum(days.values()),
                    "jours_annee": days.get(year, 0),
                    "par_lignes": has_line_dates(invoice),
                    "ttc_facture": invoice.gross.ttc,
                    "ttc_annee": cost,
                    "volume_annee": volume,
                }
            )
            item.estimated = item.estimated or invoice.type in ("estime", "acompte")
        for year, comp in components_by_year(invoice, period).items():
            item = out[year]
            for key, value in comp.items():
                item.composantes[key] = item.composantes.get(key, Decimal(0)) + value
    # Jours réellement couverts : union des périodes, un jour couvert par deux factures n'est compté qu'une fois.
    merged: list[list[date]] = []
    for start, end in sorted(periods[i.numero] for i in effective(invoices)):
        if merged and start <= merged[-1][1] + timedelta(days=1):
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    for start, end in merged:
        for year, count in _days_by_year(start, end).items():
            if year in out:
                out[year].days_covered += count
    for item in out.values():
        # La TVA absorbe les écarts d'arrondi du prorata : les postes somment exactement au total.
        ht = sum(
            item.composantes[k] for k in ("eau_potable", "assainissement", "organismes_publics")
        )
        item.composantes["tva"] = item.ttc - ht
        postes = ("eau_potable_ttc", "assainissement_ttc", "organismes_publics_ttc", "fixe_ttc")
        diff = item.ttc - sum(item.composantes[k] for k in postes)
        biggest = max(postes, key=lambda k: item.composantes[k])
        item.composantes[biggest] += diff
    return dict(sorted(out.items()))
