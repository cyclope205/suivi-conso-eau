"""Modèle d'une facture d'eau et contrôle de cohérence de ses totaux."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from .const import RUBRIQUES, TOLERANCE_EUR, TVA_MAX, TYPES, UNITES

CENT = Decimal("0.01")
TOLERANCE = Decimal(TOLERANCE_EUR)


def money(value: Decimal) -> Decimal:
    """Arrondit à deux décimales, demi vers le haut."""
    return value.quantize(CENT, ROUND_HALF_UP)


@dataclass(frozen=True)
class Line:
    """Une ligne de facture. Un montant négatif sur la rubrique « acompte » est une déduction."""

    rubrique: str
    libelle: str
    montant_ht: Decimal
    taux_tva: Decimal
    quantite: Decimal | None = None
    unite: str | None = None
    prix_unitaire_ht: Decimal | None = None
    debut: date | None = None
    fin: date | None = None

    @property
    def is_fixed(self) -> bool:
        """Vrai pour une part fixe (quantité exprimée en fraction d'année)."""
        return self.unite == "an"


@dataclass
class Totals:
    ht: Decimal
    tva: Decimal
    ttc: Decimal


@dataclass
class Invoice:
    numero: str
    date_emission: date
    type: str
    periode_debut: date
    periode_fin: date
    compteur: str = ""
    index_ancien: Decimal | None = None
    index_nouveau: Decimal | None = None
    volume_m3: Decimal | None = None
    total_ttc: Decimal | None = None
    remplace: str | None = None
    date_paiement: date | None = (
        None  # « à payer avant le » ou date de prélèvement imprimée sur la facture
    )
    image: str | None = None  # identifiant média de la photo du recto (/media)
    image_verso: str | None = None  # idem pour le verso
    lines: list[Line] = field(default_factory=list)

    @staticmethod
    def _totals(by_rate: dict[Decimal, Decimal]) -> Totals:
        ht = sum(by_rate.values(), Decimal(0))
        tva = sum((money(h * r / 100) for r, h in by_rate.items()), Decimal(0))
        return Totals(money(ht), money(tva), money(ht + tva))

    def _by_rate(self, with_acompte: bool) -> dict[Decimal, Decimal]:
        out: dict[Decimal, Decimal] = {}
        for line in self.lines:
            if line.rubrique == "acompte" and not with_acompte:
                continue
            out[line.taux_tva] = out.get(line.taux_tva, Decimal(0)) + line.montant_ht
        return out

    @property
    def gross(self) -> Totals:
        """Coût réel de la période, avant déduction d'un éventuel acompte."""
        return self._totals(self._by_rate(with_acompte=False))

    @property
    def net(self) -> Totals:
        """Montant à payer, après déduction d'un éventuel acompte."""
        return self._totals(self._by_rate(with_acompte=True))

    @property
    def components(self) -> dict[str, Decimal]:
        """Décomposition du coût réel : HT par rubrique, part fixe (abonnement) et TVA."""
        out = {
            k: Decimal(0) for k in ("eau_potable", "assainissement", "organismes_publics", "fixe")
        }
        for line in self.lines:
            if line.rubrique == "acompte":
                continue
            out[line.rubrique] += line.montant_ht
            if line.is_fixed:
                out["fixe"] += line.montant_ht
        ttc = {
            k: Decimal(0) for k in ("eau_potable", "assainissement", "organismes_publics", "fixe")
        }
        for line in self.lines:
            if line.rubrique == "acompte":
                continue
            value = line.montant_ht * (1 + line.taux_tva / 100)
            # Le TTC est réparti sans doublon : toute part fixe va dans « fixe », le reste dans sa rubrique.
            ttc["fixe" if line.is_fixed else line.rubrique] += value
        out = {k: money(v) for k, v in out.items()}
        out["tva"] = self.gross.tva
        ttc_r = {k: money(v) for k, v in ttc.items()}
        # Les quatre postes TTC (eau, assainissement, redevances, abonnement) somment exactement au total TTC de la période (écart d'arrondi sur le plus gros).
        postes = ("eau_potable", "assainissement", "organismes_publics", "fixe")
        diff = self.gross.ttc - sum(ttc_r[k] for k in postes)
        ttc_r[max(postes, key=lambda k: ttc_r[k])] += diff
        for k, v in ttc_r.items():
            out[k + "_ttc"] = v
        return out

    def ht_by_rubrique(self) -> dict[str, Decimal]:
        out: dict[str, Decimal] = {}
        for line in self.lines:
            if line.rubrique != "acompte":
                out[line.rubrique] = out.get(line.rubrique, Decimal(0)) + line.montant_ht
        return {k: money(v) for k, v in out.items()}

    def check(self) -> list[str]:
        """Liste les incohérences relevées ; une liste vide signifie une facture cohérente."""
        issues: list[str] = []
        if self.type not in TYPES:
            issues.append(f"type inconnu : {self.type}")
        if self.periode_fin < self.periode_debut:
            issues.append("la période se termine avant son début")
        if (
            self.index_ancien is not None
            and self.index_nouveau is not None
            and self.volume_m3 is not None
            and self.index_nouveau - self.index_ancien != self.volume_m3
        ):
            issues.append("le volume ne correspond pas à la différence des index")
        if self.volume_m3 is not None and self.volume_m3 < 0:
            issues.append("le volume est négatif")
        for name, idx in (("ancien", self.index_ancien), ("nouveau", self.index_nouveau)):
            if idx is not None and idx < 0:
                issues.append(f"l'index {name} est négatif")
        if (
            self.index_ancien is not None
            and self.index_nouveau is not None
            and self.index_nouveau < self.index_ancien
        ):
            issues.append("le nouvel index est inférieur à l'ancien")
        credit_allowed = (
            self.type == "regularisation"
        )  # une régularisation peut comporter des lignes en moins
        for line in self.lines:
            if not (0 <= line.taux_tva <= TVA_MAX):
                issues.append(f"{line.libelle} : taux de TVA hors plage ({line.taux_tva} %)")
            if line.rubrique != "acompte" and not credit_allowed:
                if line.montant_ht < 0:
                    issues.append(f"{line.libelle} : montant HT négatif")
                if (line.quantite is not None and line.quantite < 0) or (
                    line.prix_unitaire_ht is not None and line.prix_unitaire_ht < 0
                ):
                    issues.append(f"{line.libelle} : quantité ou prix négatif")
            if line.debut and line.fin and line.fin < line.debut:
                issues.append(f"{line.libelle} : la période de la ligne se termine avant son début")
            elif (
                line.debut
                and line.fin
                and self.periode_fin >= self.periode_debut
                and (line.fin < self.periode_debut or line.debut > self.periode_fin)
            ):
                issues.append(
                    f"{line.libelle} : la période de la ligne est hors de celle de la facture"
                )
            if line.rubrique not in RUBRIQUES:
                issues.append(f"rubrique inconnue : {line.rubrique}")
            if line.unite is not None and line.unite not in UNITES:
                issues.append(f"unité inconnue : {line.unite}")
            if line.quantite is not None and line.prix_unitaire_ht is not None:
                expected = money(line.quantite * line.prix_unitaire_ht)
                if abs(expected - line.montant_ht) > TOLERANCE:
                    issues.append(
                        f"{line.libelle} : {line.montant_ht} imprimé, {expected} recalculé"
                    )
        if self.total_ttc is not None:
            computed = self.net.ttc
            if abs(computed - self.total_ttc) > TOLERANCE:
                issues.append(f"total TTC : {self.total_ttc} imprimé, {computed} recalculé")
        return issues


def _key(numero: str) -> str:
    """Numéro de facture comparé sans tenir compte de la casse ni des espaces."""
    return "".join(numero.split()).casefold()


def replacement_problems(new: list[Invoice], known: list[Invoice]) -> list[str]:
    """Contrôle les liens « remplace » entre factures (déjà enregistrées + importées).

    Refusés : facture remplacée introuvable, auto-remplacement, deux factures qui remplacent la même,
    cycles, compteurs différents, périodes sans aucun jour commun. Seuls les problèmes qui touchent
    une facture importée sont renvoyés (les données déjà enregistrées ne sont pas re-jugées).
    """
    new_keys = {_key(i.numero) for i in new}
    allinv: dict[str, Invoice] = {_key(i.numero): i for i in known}
    allinv.update({_key(i.numero): i for i in new})
    out: list[str] = []
    claimed: dict[str, list[str]] = {}
    for key, inv in allinv.items():
        if not inv.remplace:
            continue
        target = _key(inv.remplace)
        touches = key in new_keys or target in new_keys
        if target == key:
            if touches:
                out.append(f"{inv.numero} : une facture ne peut pas se remplacer elle-même.")
            continue
        old = allinv.get(target)
        if old is None:
            if touches:
                out.append(
                    f"{inv.numero} : la facture remplacée « {inv.remplace} » est introuvable "
                    "(ni enregistrée, ni dans cet import). Vérifiez le numéro."
                )
            continue
        claimed.setdefault(target, []).append(inv.numero)
        if not touches:
            continue
        if old.compteur and inv.compteur and _key(old.compteur) != _key(inv.compteur):
            out.append(
                f"{inv.numero} : remplace {old.numero} mais les compteurs diffèrent ({inv.compteur} / {old.compteur})."
            )
        if inv.periode_debut > old.periode_fin or old.periode_debut > inv.periode_fin:
            out.append(
                f"{inv.numero} : remplace {old.numero} mais leurs périodes n'ont aucun jour en commun."
            )
    for target, sources in claimed.items():
        if len(sources) > 1 and (target in new_keys or any(_key(s) in new_keys for s in sources)):
            out.append(
                f"{allinv[target].numero} est remplacée par plusieurs factures : {', '.join(sources)}."
            )
    # Cycles : on suit les liens depuis chaque facture ; revenir sur une facture déjà vue est un cycle.
    reported: set[str] = set()
    for start in allinv:
        seen = [start]
        cur = start
        while True:
            nxt = allinv[cur].remplace
            if not nxt or _key(nxt) not in allinv or _key(nxt) == cur:
                break
            cur = _key(nxt)
            if cur in seen:
                members = seen[seen.index(cur) :]
                label = " → ".join(allinv[m].numero for m in members + [cur])
                if label not in reported and any(m in new_keys for m in members):
                    reported.add(label)
                    out.append(f"Les factures se remplacent en boucle : {label}.")
                break
            seen.append(cur)
    out.extend(_overlap_problems(allinv, new_keys))
    return out


def _overlap_problems(allinv: dict[str, Invoice], new_keys: set[str]) -> list[str]:
    """Deux factures effectives ne peuvent partager que le jour du relevé (1 jour au plus)."""
    replaced = {_key(i.remplace) for i in allinv.values() if i.remplace}
    live = sorted(
        (
            (k, i)
            for k, i in allinv.items()
            # Un lien « remplace » introuvable est déjà signalé : pas de second message pour la même cause.
            if k not in replaced and not (i.remplace and _key(i.remplace) not in allinv)
        ),
        key=lambda ki: (ki[1].periode_debut, ki[1].periode_fin),
    )
    out: list[str] = []
    for n, (ka, a) in enumerate(live):
        for kb, b in live[n + 1 :]:
            if b.periode_debut > a.periode_fin:
                break  # triées par début : plus rien ne peut chevaucher a
            if a.compteur and b.compteur and _key(a.compteur) != _key(b.compteur):
                continue  # deux compteurs distincts peuvent facturer la même période
            if ka not in new_keys and kb not in new_keys:
                continue
            common = (min(a.periode_fin, b.periode_fin) - b.periode_debut).days + 1
            if common > 1:
                out.append(
                    f"{a.numero} ({a.periode_debut:%d/%m/%Y} → {a.periode_fin:%d/%m/%Y}) et "
                    f"{b.numero} ({b.periode_debut:%d/%m/%Y} → {b.periode_fin:%d/%m/%Y}) "
                    f"se chevauchent sur {common} jours."
                )
    return out


def completions(existing: list[Invoice], new: list[Invoice]) -> list[tuple[Invoice, Invoice]]:
    """Factures déjà enregistrées (même numéro) à qui il manque la date de paiement que le nouvel import apporte."""
    by_key = {_key(i.numero): i for i in existing}
    out = []
    for inv in new:
        old = by_key.get(_key(inv.numero))
        if old is not None and old.date_paiement is None and inv.date_paiement is not None:
            out.append((old, inv))
    return out


def pending_links(new: list[Invoice], existing: list[Invoice]) -> list[tuple[Invoice, Invoice]]:
    """Liens « remplace » manquants sur des régularisations déjà enregistrées.

    Pour chaque acompte importé, une régularisation enregistrée sans lien qui déduit un acompte, même
    compteur (connu des deux côtés) et période qui recoupe celle de l'acompte, est rattachée à lui,
    seulement si le rapprochement est unique des deux côtés. Renvoie des paires (régularisation, acompte).
    """
    taken = {_key(i.remplace) for i in [*existing, *new] if i.remplace}
    pairs: list[tuple[Invoice, Invoice]] = []
    for acompte in new:
        if acompte.type != "acompte" or _key(acompte.numero) in taken or not acompte.compteur:
            continue
        found = [
            reg
            for reg in existing
            if reg.type == "regularisation"
            and not reg.remplace
            and any(line.rubrique == "acompte" for line in reg.lines)
            and reg.compteur
            and _key(reg.compteur) == _key(acompte.compteur)
            and reg.periode_debut <= acompte.periode_fin
            and acompte.periode_debut <= reg.periode_fin
        ]
        if len(found) == 1:
            pairs.append((found[0], acompte))
    regs = [id(reg) for reg, _ in pairs]
    return [
        (reg, ac) for reg, ac in pairs if regs.count(id(reg)) == 1
    ]  # une régularisation, un seul acompte


def with_links(existing: list[Invoice], links: list[tuple[Invoice, Invoice]]) -> list[Invoice]:
    """Copie des factures enregistrées où les liens manquants sont posés (rien n'est modifié sur place)."""
    by_id = {id(reg): replace(reg, remplace=ac.numero) for reg, ac in links}
    return [by_id.get(id(inv), inv) for inv in existing]


def find_duplicate(existing: list[Invoice], new: Invoice) -> str | None:
    """Explique pourquoi `new` est un doublon d'une facture déjà enregistrée, sinon None.

    Doublon : même numéro (casse et espaces ignorés), ou mêmes dates d'émission et de période
    et même total TTC sous un numéro différent (numéro mal lu ou ressaisi).
    """
    for old in existing:
        if _key(old.numero) == _key(new.numero):
            return f"doublon : la facture {old.numero} est déjà enregistrée"
        if (
            old.date_emission == new.date_emission
            and old.periode_debut == new.periode_debut
            and old.periode_fin == new.periode_fin
            and old.gross.ttc == new.gross.ttc
        ):
            return f"doublon probable : mêmes dates et même total que la facture {old.numero}"
    return None
