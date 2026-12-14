# FAOSTAT Food Balances: official hierarchy reference

## Scope

This increment records the hierarchy described in Table 5 of the FAO *Food Balance Sheets and Supply Utilization Accounts Resource Handbook 2025* (FAO Statistical Development Series No. 20, 2025; DOI: https://doi.org/10.4060/cd4472en).

The handbook defines the FBS commodity list as a hierarchical classification of standardized commodities. It distinguishes:
- FBS groups;
- first-level aggregation;
- second-level aggregation;
- total.

The handbook also states that the FBS commodity list is used for FBS dissemination, not SUA compilation. CPC expanded is used in the SUA framework. These are different classification layers and must not be joined by numeric-code coincidence.

## Recorded relations

`data/references/faostat_fbs_product_relations.csv` contains 23 candidate parent-child edges:

- Grand Total (2901) → Vegetal Products (2903), Animal Products (2941);
- Vegetal Products (2903) → 14 first-level groups listed in Table 5;
- Animal Products (2941) → 7 first-level groups listed in Table 5.

**All edges are provisional.** Table 5 names the groups and levels but does not print their FAOSTAT item codes. The codes were associated with the observed project inventory by their labels, not by an official code-bearing crosswalk. The relation file explicitly records this limitation. Do not use these edges to produce validated disjoint sums until the code correspondence is confirmed against an authoritative FAOSTAT reference that includes both codes and labels.

The observed code `2920 — Fruits and Vegetables - Excluding Wine` is not present as a distinct node in Table 5. It remains unresolved; no edge is inferred for it.

## Important non-equivalences

- A parent-child aggregation edge is not a processing relation.
- A commodity tree edge is not automatically a mass-conversion factor.
- A product may be standardized to a primary equivalent in FBS while remaining a separate derived product in SUA.
- Co-products and multiple processing paths require process-specific relations; they must not be represented as a simple additive hierarchy.
- CPC expanded, HS and FBS commodity codes remain separate code systems. Any correspondence requires its own explicit, versioned reference.

## Source and licence

FAO. 2025. *Food balance sheets and supply utilization accounts resource handbook 2025*. FAO Statistical Development Series, No. 20. Rome. https://doi.org/10.4060/cd4472en

The handbook is published under CC BY 4.0. The source registry records the source version and intended use. The project retains the required attribution.

## Next validation step

Acquire an official, versioned FAOSTAT FBS item reference that exposes both item codes and labels for the November 2026 release. Reconcile every candidate node by exact code and label. Only then promote confirmed relations and aggregate roles from provisional to validated. Keep the CPC correspondence and commodity-processing/conversion work as separate tasks.
