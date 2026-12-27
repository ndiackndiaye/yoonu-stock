"""Yoonu Data - Projet portfolio : Gestion et optimisation des stocks (Yoonu Stock).

Lancer en local :  streamlit run app.py
Les données fournies sont FICTIVES. Tu peux importer ton propre catalogue et tes mouvements de stock.
"""
import base64
import io
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st
import streamlit.components.v1 as components

import stock

NOM_APP = "Yoonu Stock"   # change ici le nom si tu préfères « Yoonou Stock »
VERT, GRIS, ROUGE, AMBRE = "#0F4C3A", "#8A8F94", "#B3261E", "#B7791F"
RACINE = Path(__file__).parent
COULEURS_STATUT = {"Rupture": ROUGE, "À commander": AMBRE, "Dormant": GRIS, "Surstock": "#5E9C84", "OK": VERT}

st.set_page_config(page_title=f"{NOM_APP} - Gestion des stocks", page_icon="📦", layout="wide")
components.html(
    "<script>const d=window.parent.document.documentElement;"
    "d.lang='fr';d.setAttribute('translate','no');</script>",
    height=0,
)


def logo_html():
    chemin = RACINE / "assets" / "logo.svg"
    if not chemin.exists():
        return ""
    b64 = base64.b64encode(chemin.read_bytes()).decode()
    return f'<img src="data:image/svg+xml;base64,{b64}" style="width:100%;border-radius:8px" alt="Yoonu Data">'


@st.cache_data
def charger_demo():
    lire = lambda f: pd.read_csv(RACINE / "data" / f, sep=";", encoding="utf-8-sig")
    return lire("produits_FICTIF.csv"), lire("mouvements_FICTIF.csv")


def lire_fichier(fichier):
    if fichier.name.lower().endswith((".xlsx", ".xls")):
        return pd.read_excel(fichier)
    contenu = fichier.getvalue()
    for enc in ("utf-8-sig", "latin-1"):
        try:
            return pd.read_csv(io.BytesIO(contenu), sep=None, engine="python", encoding=enc)
        except UnicodeDecodeError:
            continue
    raise ValueError("encodage illisible")


# ---------- Barre latérale ----------
if logo_html():
    st.sidebar.markdown(logo_html(), unsafe_allow_html=True)
st.sidebar.markdown(f"**{NOM_APP}** : gestion et optimisation des stocks")
up_p = st.sidebar.file_uploader("Catalogue produits (optionnel)", type=["csv", "xlsx", "xls"])
up_m = st.sidebar.file_uploader("Mouvements de stock (optionnel)", type=["csv", "xlsx", "xls"])
if bool(up_p) != bool(up_m):
    st.sidebar.warning("Importe les deux fichiers pour utiliser tes données. En attendant, la démonstration est affichée.")
demo = not (up_p and up_m)
try:
    brut_p, brut_m = charger_demo() if demo else (lire_fichier(up_p), lire_fichier(up_m))
    prod, mouv, infos = stock.preparer(brut_p, brut_m)
except Exception as e:
    st.error(f"Fichiers non utilisables : {e}")
    st.stop()
if prod.empty or mouv.empty:
    st.error("Aucune donnée exploitable dans ces fichiers.")
    st.stop()

st.sidebar.divider()
st.sidebar.markdown("**Paramètres de calcul**")
niveau = st.sidebar.selectbox("Niveau de service visé", [90, 95, 98], index=1, format_func=lambda x: f"{x} %",
                              help="Probabilité de ne pas être en rupture pendant le délai de livraison.")
jours_cible = st.sidebar.slider("Jours de ventes à couvrir par commande", 7, 60, 30, 1)
seuil_dormant = st.sidebar.slider("Produit dormant après (jours sans vente)", 30, 180, 60, 10)
seuil_surstock = st.sidebar.slider("Surstock au-delà de (jours de couverture)", 45, 180, 90, 5)
st.sidebar.divider()
cats = st.sidebar.multiselect("Catégories", sorted(prod["Categorie"].unique()))
fours = st.sidebar.multiselect("Fournisseurs", sorted(prod["Fournisseur"].unique()))

with st.spinner("Calcul des stocks..."):
    niveaux = stock.niveaux_stock(prod, mouv)
    a_tout = stock.analyser(prod, mouv, niveaux, stock.Z_SERVICE[niveau], jours_cible, 28, seuil_dormant, seuil_surstock)
a = a_tout
if cats:
    a = a[a["Categorie"].isin(cats)]
if fours:
    a = a[a["Fournisseur"].isin(fours)]
if a.empty:
    st.warning("Aucun produit pour ces filtres.")
    st.stop()
niv = niveaux[a["SKU"]]
k = stock.kpis(a, niv, mouv, prod)
four = stock.fournisseurs(prod[prod["SKU"].isin(a["SKU"])], mouv, a)
perd = stock.pertes(prod[prod["SKU"].isin(a["SKU"])], mouv)

# ---------- En-tête ----------
st.title("Gestion et optimisation des stocks")
if demo:
    st.info("Projet de démonstration Yoonu Data : toutes les données (produits, fournisseurs, quantités, prix) sont **fictives**.")
st.caption(f"{len(a)} produits suivis du {niveaux.index.min():%d/%m/%Y} au {niveaux.index.max():%d/%m/%Y}. "
           f"{infos['doublons']} doublon(s) retiré(s), {infos['ignorees']} ligne(s) ignorée(s) à l'import.")
if k["negatifs"]:
    st.warning(f"{k['negatifs']} produit(s) ont un stock négatif à un moment : les mouvements ou le stock initial sont incohérents. Les résultats de ces produits sont à vérifier.")

c1, c2, c3, c4, c5, c6 = st.columns(6)
c1.metric("Valeur du stock", stock.fcfa(k["valeur_stock"]))
c2.metric("En rupture", f"{k['ruptures']} / {k['produits']}")
c3.metric("À commander", k["a_commander"])
c4.metric("Stock dormant", stock.fcfa(k["dormant_valeur"]), f"{k['dormants']} produit(s)", delta_color="off")
c5.metric("Pertes (période)", stock.fcfa(k["pertes_valeur"]))
c6.metric("Couverture moyenne", "n/a" if pd.isna(k["couverture_j"]) else f"{k['couverture_j']:.0f} jours")

t1, t2, t3, t4, t5, t6, t7 = st.tabs(["Vue d'ensemble", "Réapprovisionnement", "Dormant et surstock", "Fournisseurs", "Pertes",
                                     "Recommandations", "Fiche projet"])

with t1:
    g1, g2 = st.columns(2)
    serie = stock.valeur_stock_dans_le_temps(prod[prod["SKU"].isin(a["SKU"])], niv).reset_index()
    serie.columns = ["Date", "Valeur (FCFA)"]
    g1.plotly_chart(px.area(serie, x="Date", y="Valeur (FCFA)", color_discrete_sequence=[VERT], title="Valeur du stock dans le temps (FCFA)"))
    par_cat = a.groupby("Categorie")["Valeur_stock"].sum().sort_values(ascending=False).reset_index()
    g2.plotly_chart(px.bar(par_cat, x="Categorie", y="Valeur_stock", color_discrete_sequence=[GRIS], title="Valeur du stock par catégorie (FCFA)"))
    h1, h2 = st.columns(2)
    statuts = a["Statut"].value_counts().reindex(list(COULEURS_STATUT), fill_value=0).reset_index()
    statuts.columns = ["Statut", "Produits"]
    h1.plotly_chart(px.bar(statuts, x="Statut", y="Produits", color="Statut", color_discrete_map=COULEURS_STATUT,
                           title="Produits par situation de stock").update_layout(showlegend=False))
    abc = a.sort_values("CA", ascending=False).reset_index(drop=True)
    abc["Cumul (%)"] = (abc["CA"].cumsum() / abc["CA"].sum() * 100).round(1) if abc["CA"].sum() else 0
    fa = px.bar(abc, x="Produit", y="CA", color="Classe_ABC", title="Analyse ABC : chiffre d'affaires par produit (FCFA)",
                color_discrete_map={"A": VERT, "B": "#5E9C84", "C": GRIS})
    fa.update_xaxes(showticklabels=False)
    h2.plotly_chart(fa)
    st.caption("Classe A : produits qui font 80 % du chiffre d'affaires. B : les 15 % suivants. C : les 5 % restants.")

with t2:
    cmd = a[(a["Qte_conseillee"] > 0) | (a["Statut"] == "Rupture")].sort_values(["Statut", "Valeur_a_commander"], ascending=[True, False])
    st.markdown(f"**{len(cmd)} produit(s) à réapprovisionner**, pour environ **{stock.fcfa(cmd['Valeur_a_commander'].sum())}** d'achats.")
    st.caption(f"Seuil de commande = ventes moyennes par jour × délai de livraison + stock de sécurité (niveau de service {niveau} %). "
               f"Quantité conseillée = de quoi remonter au seuil et couvrir {jours_cible} jours de ventes.")
    if cmd.empty:
        st.success("Aucun produit sous son seuil de commande.")
    else:
        vue = cmd[["Produit", "Fournisseur", "Statut", "Stock", "Couverture_j", "Seuil_commande", "Qte_conseillee", "Valeur_a_commander"]].copy()
        vue["Couverture_j"] = vue["Couverture_j"].replace(np.inf, np.nan).round(1)
        vue["Seuil_commande"] = vue["Seuil_commande"].round(0)
        vue["Valeur_a_commander"] = vue["Valeur_a_commander"].round(0)
        vue.columns = ["Produit", "Fournisseur", "Situation", "Stock", "Couverture (j)", "Seuil de commande", "Quantité conseillée", "Valeur à commander (FCFA)"]
        st.dataframe(vue, hide_index=True)
        st.download_button("Télécharger la liste d'achats (CSV)", vue.sort_values("Fournisseur").to_csv(index=False, sep=";").encode("utf-8-sig"),
                           file_name="liste_achats.csv", mime="text/csv")
        par_f = cmd.groupby("Fournisseur")["Valeur_a_commander"].sum().sort_values().reset_index()
        st.plotly_chart(px.bar(par_f, x="Valeur_a_commander", y="Fournisseur", orientation="h", color_discrete_sequence=[VERT],
                               title="Achats conseillés par fournisseur (FCFA)"))
    st.subheader("Détail d'un produit")
    choix = st.selectbox("Produit", a["SKU"], format_func=lambda s: a.loc[a["SKU"] == s, "Produit"].iloc[0])
    ligne = a[a["SKU"] == choix].iloc[0]
    courbe = niveaux[choix].reset_index()
    courbe.columns = ["Date", "Stock"]
    fp = px.line(courbe, x="Date", y="Stock", color_discrete_sequence=[VERT], title=f"Niveau de stock : {ligne['Produit']}")
    fp.add_hline(y=float(ligne["Seuil_commande"]), line_dash="dash", line_color=AMBRE, annotation_text="Seuil de commande")
    st.plotly_chart(fp)

with t3:
    dorm = a[a["Statut"].isin(["Dormant", "Surstock"])].sort_values("Valeur_stock", ascending=False)
    st.markdown(f"**{len(dorm)} produit(s)** immobilisent **{stock.fcfa(dorm['Valeur_stock'].sum())}** : dormants (aucune vente récente) ou en surstock.")
    if dorm.empty:
        st.success("Aucun produit dormant ni en surstock avec ces seuils.")
    else:
        vue = dorm[["Produit", "Categorie", "Statut", "Stock", "Jours_sans_vente", "Couverture_j", "Valeur_stock"]].copy()
        vue["Couverture_j"] = vue["Couverture_j"].replace(np.inf, np.nan).round(0)
        vue["Valeur_stock"] = vue["Valeur_stock"].round(0)
        vue.columns = ["Produit", "Catégorie", "Situation", "Stock", "Jours sans vente", "Couverture (j)", "Valeur immobilisée (FCFA)"]
        st.dataframe(vue, hide_index=True)
        st.plotly_chart(px.bar(dorm.sort_values("Valeur_stock"), x="Valeur_stock", y="Produit", orientation="h", color="Statut",
                               color_discrete_map=COULEURS_STATUT, title="Valeur immobilisée par produit (FCFA)"))

with t4:
    if four.empty:
        st.info("Aucune réception enregistrée.")
    else:
        st.caption("Délai réel = date de réception moins date de commande. Il faut renseigner la colonne « Commande_le » sur les réceptions.")
        aff = four[["Fournisseur", "Produits", "Receptions", "Delai_annonce", "Delai_reel", "Retard_moyen_j", "Taux_rupture_pct", "Taux_pertes_pct"]].round(1)
        aff.columns = ["Fournisseur", "Produits fournis", "Réceptions", "Délai annoncé (j)", "Délai réel (j)", "Retard moyen (j)", "Jours de rupture (%)", "Pertes (% valeur reçue)"]
        st.dataframe(aff, hide_index=True)
        st.plotly_chart(px.bar(four.sort_values("Retard_moyen_j"), x="Retard_moyen_j", y="Fournisseur", orientation="h",
                               color_discrete_sequence=[VERT], title="Retard moyen de livraison (jours)"))

with t5:
    if perd.empty:
        st.success("Aucune perte enregistrée sur la période.")
    else:
        p1, p2 = st.columns(2)
        par_motif = perd.groupby("Motif")["Valeur"].sum().sort_values(ascending=False).reset_index()
        p1.plotly_chart(px.bar(par_motif, x="Motif", y="Valeur", color_discrete_sequence=[GRIS], title="Pertes par motif (FCFA)"))
        par_cat = perd.groupby("Categorie")["Valeur"].sum().sort_values(ascending=False).reset_index()
        p2.plotly_chart(px.bar(par_cat, x="Categorie", y="Valeur", color_discrete_sequence=[VERT], title="Pertes par catégorie (FCFA)"))
        perd["Mois"] = perd["Date"].dt.to_period("M").dt.to_timestamp()
        mens = perd.groupby("Mois")["Valeur"].sum().reset_index()
        st.plotly_chart(px.bar(mens, x="Mois", y="Valeur", color_discrete_sequence=[ROUGE], title="Pertes par mois (FCFA)"))
        top = perd.groupby("Produit")["Valeur"].sum().sort_values(ascending=False).head(10).reset_index()
        st.dataframe(top.rename(columns={"Valeur": "Valeur perdue (FCFA)"}).round(0), hide_index=True)

with t6:
    st.subheader("Ce que nous recommandons au responsable des achats")
    for i, r in enumerate(stock.recommandations(a, k, four, jours_cible), start=1):
        st.markdown(f"{i}. {r}")
    st.caption("Les recommandations sont calculées à partir des résultats affichés et changent avec les paramètres.")

with t7:
    st.markdown(f"""
**Problème métier.** Un commerce ou un grossiste perd de l'argent quand un produit vendeur est en rupture, quand de l'argent dort dans des produits qui ne se vendent plus, quand la marchandise périme ou casse, et quand un fournisseur livre en retard. Les décisions d'achat se prennent souvent « à l'œil ».

**Problématique analytique.** Comment savoir, produit par produit, quand et combien commander, quels stocks immobilisent de l'argent, et quels fournisseurs ou quelles pertes coûtent le plus ?

**Données.** Deux tables **fictives** : un catalogue (produit, catégorie, fournisseur, coût, prix, délai annoncé, stock initial) et un journal de mouvements (réceptions, ventes, pertes) sur environ 9 mois.

**Méthodologie.**
1. Reconstitution du stock de chaque produit jour après jour à partir du stock initial et des mouvements.
2. Ventes moyennes par jour sur les 4 dernières semaines et variabilité sur 90 jours.
3. Seuil de commande = ventes par jour × délai de livraison + stock de sécurité (niveau de service au choix).
4. Quantité conseillée pour couvrir le nombre de jours choisi.
5. Classement des produits : rupture, à commander, dormant, surstock, OK ; analyse ABC sur le chiffre d'affaires.
6. Fournisseurs : délai réel contre délai annoncé, pertes, ruptures.

**Outils.** Python, pandas, Plotly, Streamlit, GitHub.

**Résultats (filtres actuels).** {k['ruptures']} produit(s) en rupture, {k['a_commander']} à commander, {stock.fcfa(k['dormant_valeur'])} immobilisés en stock dormant, {stock.fcfa(k['pertes_valeur'])} de pertes.

**Limites.** Le calcul suppose une demande assez régulière et un délai de livraison stable. Il ne tient pas compte des promotions, de la saisonnalité fine, des contraintes de stockage ni des quantités minimales de commande. Les ventes manquées pendant une rupture ne sont pas enregistrées : la demande réelle est donc sous-estimée pour les produits souvent en rupture.
""")
