# Yoonu Stock : gestion et optimisation des stocks

Projet de portfolio Yoonu Data. Données fictives incluses (`data/produits_FICTIF.csv` et `data/mouvements_FICTIF.csv`).

## Lancer en local
```bash
python -m venv .venv
# Windows : .venv\Scripts\activate    |    Mac/Linux : source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

## Formats des fichiers à importer (CSV ou Excel)
**Catalogue produits** (obligatoires) : `SKU, Produit, Categorie, Fournisseur, Cout_unitaire_FCFA, Prix_vente_FCFA, Delai_annonce_jours, Stock_initial`
(`Stock_initial` = quantité en stock la veille de la première date des mouvements).

**Mouvements** (obligatoires) : `Date, SKU, Type_mouvement, Quantite`
- `Type_mouvement` : `Réception`, `Vente` ou `Perte` (les autres valeurs sont ignorées).
- Facultatives : `Commande_le` (date de commande, sur les réceptions, pour mesurer les retards des fournisseurs) et `Motif` (sur les pertes : Péremption, Casse, Vol / écart d'inventaire...).

## Mettre en ligne (gratuit)
1. Nouveau dépôt GitHub `yoonu-stock` (public : seules des données fictives y figurent).
2. share.streamlit.io > Create app > dépôt `yoonu-stock`, branche `main`, fichier `app.py`.

## Méthode (résumé)
Seuil de commande = ventes moyennes par jour × délai de livraison + stock de sécurité. Le stock de sécurité vaut z × écart-type des ventes journalières × racine du délai (z = 1,28, 1,65 ou 2,05 pour 90, 95 ou 98 % de niveau de service). Hypothèses : demande assez régulière, délai stable. Voir l'onglet « Fiche projet » pour les limites.
