"""Logique métier du projet « Gestion et optimisation des stocks » (sans interface)."""
import numpy as np
import pandas as pd

REQ_PRODUITS = ["SKU", "Produit", "Categorie", "Fournisseur", "Cout_unitaire_FCFA", "Prix_vente_FCFA",
                "Delai_annonce_jours", "Stock_initial"]
REQ_MOUV = ["Date", "SKU", "Type_mouvement", "Quantite"]
ENTREES, SORTIES = {"Réception"}, {"Vente", "Perte"}
Z_SERVICE = {90: 1.28, 95: 1.65, 98: 2.05}


def fcfa(n):
    try:
        return f"{int(round(n)):,}".replace(",", " ") + " FCFA"
    except (TypeError, ValueError):
        return "0 FCFA"


def preparer(produits, mouvements):
    """Nettoie les deux tables. Retourne (produits, mouvements, infos)."""
    p, m = produits.copy(), mouvements.copy()
    p.columns = [str(c).strip() for c in p.columns]
    m.columns = [str(c).strip() for c in m.columns]
    for nom, df, req in (("produits", p, REQ_PRODUITS), ("mouvements", m, REQ_MOUV)):
        manquantes = [c for c in req if c not in df.columns]
        if manquantes:
            raise ValueError(f"Colonnes manquantes dans le fichier {nom} : " + ", ".join(manquantes))
    for c in ["SKU", "Produit", "Categorie", "Fournisseur"]:
        p[c] = p[c].astype("string").str.strip().astype(str)
    for c in ["Cout_unitaire_FCFA", "Prix_vente_FCFA", "Delai_annonce_jours", "Stock_initial"]:
        p[c] = pd.to_numeric(p[c], errors="coerce")
    p = p.drop_duplicates(subset="SKU").dropna(subset=["Cout_unitaire_FCFA", "Prix_vente_FCFA"])
    p["Delai_annonce_jours"] = p["Delai_annonce_jours"].fillna(7)
    p["Stock_initial"] = p["Stock_initial"].fillna(0)
    m["SKU"] = m["SKU"].astype("string").str.strip().astype(str)
    m["Type_mouvement"] = m["Type_mouvement"].astype("string").str.strip().astype(str)
    m["Date"] = pd.to_datetime(m["Date"], dayfirst=True, errors="coerce")
    m["Quantite"] = pd.to_numeric(m["Quantite"], errors="coerce").abs()
    for c in ("Commande_le", "Motif"):
        if c not in m.columns:
            m[c] = pd.NaT if c == "Commande_le" else ""
    m["Commande_le"] = pd.to_datetime(m["Commande_le"], dayfirst=True, errors="coerce")
    m["Motif"] = m["Motif"].fillna("").astype(str)
    avant = len(m)
    m = m.drop_duplicates()
    infos = {"doublons": avant - len(m)}
    valides = m["Date"].notna() & m["Quantite"].notna() & m["Type_mouvement"].isin(ENTREES | SORTIES) & m["SKU"].isin(p["SKU"])
    infos["ignorees"] = int((~valides).sum())
    m = m[valides].reset_index(drop=True)
    return p.reset_index(drop=True), m, infos


def niveaux_stock(p, m):
    """Stock de fin de journée par produit (lignes : jours, colonnes : SKU)."""
    jours = pd.date_range(m["Date"].min(), m["Date"].max())
    signe = np.where(m["Type_mouvement"].isin(ENTREES), 1, -1)
    delta = (m.assign(q=m["Quantite"] * signe).pivot_table(index="Date", columns="SKU", values="q", aggfunc="sum")
             .reindex(jours).reindex(columns=p["SKU"]).fillna(0))
    initial = p.set_index("SKU")["Stock_initial"]
    return delta.cumsum() + initial


def ventes_journalieres(p, m, jours):
    v = m[m["Type_mouvement"] == "Vente"].pivot_table(index="Date", columns="SKU", values="Quantite", aggfunc="sum")
    return v.reindex(jours).reindex(columns=p["SKU"]).fillna(0)


def analyser(p, m, niveaux, z=1.65, jours_cible=30, fenetre=28, seuil_dormant=60, seuil_surstock=90):
    """Une ligne par produit : stock, couverture, seuil de commande, quantité conseillée, statut."""
    jours = niveaux.index
    ventes = ventes_journalieres(p, m, jours)
    fin = jours[-1]
    d = p.set_index("SKU").copy()
    d["Stock"] = niveaux.iloc[-1].clip(lower=0)
    d["Valeur_stock"] = d["Stock"] * d["Cout_unitaire_FCFA"]
    d["Ventes_total"] = ventes.sum()
    d["CA"] = d["Ventes_total"] * d["Prix_vente_FCFA"]
    d["Marge"] = d["Ventes_total"] * (d["Prix_vente_FCFA"] - d["Cout_unitaire_FCFA"])
    d["Demande_jour"] = ventes.tail(fenetre).mean()
    ecart = ventes.tail(90).std().fillna(0)
    d["Couverture_j"] = np.where(d["Demande_jour"] > 0, d["Stock"] / d["Demande_jour"].replace(0, np.nan), np.inf)
    derniere = m[m["Type_mouvement"] == "Vente"].groupby("SKU")["Date"].max()
    d["Jours_sans_vente"] = (fin - d.index.map(derniere)).days
    d["Jours_sans_vente"] = d["Jours_sans_vente"].fillna(len(jours))
    d["Stock_securite"] = z * ecart * np.sqrt(d["Delai_annonce_jours"])
    d["Seuil_commande"] = d["Demande_jour"] * d["Delai_annonce_jours"] + d["Stock_securite"]
    besoin = d["Seuil_commande"] + d["Demande_jour"] * jours_cible - d["Stock"]
    d["Qte_conseillee"] = np.where(d["Stock"] <= d["Seuil_commande"], np.ceil(besoin.clip(lower=0)), 0).astype(int)
    d["Valeur_a_commander"] = d["Qte_conseillee"] * d["Cout_unitaire_FCFA"]
    d["Jours_rupture_pct"] = (niveaux <= 0).mean() * 100
    d["Valeur_pertes"] = (m[m["Type_mouvement"] == "Perte"].groupby("SKU")["Quantite"].sum().reindex(d.index).fillna(0) * d["Cout_unitaire_FCFA"])
    statut = np.select(
        [d["Stock"] <= 0, (d["Demande_jour"] > 0) & (d["Stock"] <= d["Seuil_commande"]),
         (d["Jours_sans_vente"] > seuil_dormant) & (d["Stock"] > 0), d["Couverture_j"] > seuil_surstock],
        ["Rupture", "À commander", "Dormant", "Surstock"], default="OK")
    d["Statut"] = statut
    tri = d.sort_values("CA", ascending=False)
    part = tri["CA"].cumsum() / tri["CA"].sum() * 100 if tri["CA"].sum() else tri["CA"] * 0
    d["Classe_ABC"] = np.where(part.reindex(d.index) <= 80, "A", np.where(part.reindex(d.index) <= 95, "B", "C"))
    return d.reset_index()


def valeur_stock_dans_le_temps(p, niveaux):
    cout = p.set_index("SKU")["Cout_unitaire_FCFA"]
    return (niveaux.clip(lower=0) * cout).sum(axis=1)


def kpis(a, niveaux, m, p):
    cout_ventes_jour = (a["Ventes_total"] * a["Cout_unitaire_FCFA"]).sum() / max(len(niveaux), 1)
    valeur = a["Valeur_stock"].sum()
    return {
        "valeur_stock": valeur,
        "ruptures": int((a["Statut"] == "Rupture").sum()),
        "a_commander": int((a["Statut"] == "À commander").sum()),
        "dormant_valeur": a.loc[a["Statut"] == "Dormant", "Valeur_stock"].sum(),
        "dormants": int((a["Statut"] == "Dormant").sum()),
        "pertes_valeur": a["Valeur_pertes"].sum(),
        "couverture_j": valeur / cout_ventes_jour if cout_ventes_jour else float("nan"),
        "produits": len(a),
        "negatifs": int((niveaux < 0).any().sum()),
    }


def fournisseurs(p, m, a):
    r = m[(m["Type_mouvement"] == "Réception")].merge(p[["SKU", "Fournisseur", "Delai_annonce_jours", "Cout_unitaire_FCFA"]], on="SKU")
    r["Delai_reel"] = (r["Date"] - r["Commande_le"]).dt.days
    r["Valeur"] = r["Quantite"] * r["Cout_unitaire_FCFA"]
    g = r.groupby("Fournisseur").agg(Receptions=("SKU", "count"), Delai_annonce=("Delai_annonce_jours", "mean"),
                                     Delai_reel=("Delai_reel", "mean"), Valeur_recue=("Valeur", "sum")).reset_index()
    g["Retard_moyen_j"] = g["Delai_reel"] - g["Delai_annonce"]
    x = a.groupby("Fournisseur").agg(Valeur_pertes=("Valeur_pertes", "sum"), Taux_rupture_pct=("Jours_rupture_pct", "mean"),
                                     Produits=("SKU", "count")).reset_index()
    g = g.merge(x, on="Fournisseur", how="outer")
    g["Taux_pertes_pct"] = np.where(g["Valeur_recue"] > 0, g["Valeur_pertes"] / g["Valeur_recue"] * 100, 0.0)
    return g.sort_values("Retard_moyen_j", ascending=False).reset_index(drop=True)


def pertes(p, m):
    x = m[m["Type_mouvement"] == "Perte"].merge(p[["SKU", "Produit", "Categorie", "Cout_unitaire_FCFA"]], on="SKU")
    x["Valeur"] = x["Quantite"] * x["Cout_unitaire_FCFA"]
    x["Motif"] = x["Motif"].replace("", "Non précisé")
    return x


def recommandations(a, k, four, jours_cible):
    recs = []
    if k["ruptures"]:
        noms = ", ".join(a.loc[a["Statut"] == "Rupture"].sort_values("CA", ascending=False)["Produit"].head(3))
        recs.append(f"**Réapprovisionner d'urgence les {k['ruptures']} produit(s) en rupture**, en commençant par les plus vendeurs : {noms}.")
    cmd = a[a["Qte_conseillee"] > 0]
    if len(cmd):
        recs.append(f"**Passer les commandes conseillées** : {len(cmd)} produit(s) sont sous leur seuil de commande, pour environ {fcfa(cmd['Valeur_a_commander'].sum())} d'achats (de quoi couvrir {jours_cible} jours de ventes). L'onglet « Réapprovisionnement » donne la liste par fournisseur.")
    if k["dormants"]:
        recs.append(f"**Écouler le stock dormant** : {k['dormants']} produit(s) ne se vendent plus et immobilisent {fcfa(k['dormant_valeur'])}. Prévoir une promotion, un lot ou un retour fournisseur, et arrêter de les recommander.")
    sur = a[a["Statut"] == "Surstock"]
    if len(sur):
        recs.append(f"**Réduire le surstock** de {len(sur)} produit(s) qui couvrent plus de 90 jours de ventes : suspendre les commandes jusqu'au retour à un niveau normal.")
    if len(four) and four["Retard_moyen_j"].notna().any():
        w = four.dropna(subset=["Retard_moyen_j"]).iloc[0]
        if w["Retard_moyen_j"] >= 1.5:
            recs.append(f"**Renégocier avec {w['Fournisseur']}** : ses livraisons arrivent en moyenne {w['Retard_moyen_j']:.1f} jour(s) plus tard que le délai annoncé. En attendant, commander plus tôt chez lui.")
    if k["pertes_valeur"]:
        recs.append(f"**Réduire les pertes** ({fcfa(k['pertes_valeur'])} sur la période) : suivre les dates de péremption, appliquer la règle « premier entré, premier sorti » et compter les produits sensibles chaque semaine.")
    a_nb = int((a["Classe_ABC"] == "A").sum())
    recs.append(f"**Protéger les produits de classe A** : {a_nb} produit(s) font 80 % du chiffre d'affaires. Ce sont eux qui ne doivent jamais être en rupture.")
    return recs
