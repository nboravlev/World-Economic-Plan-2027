# FAOSTAT product hierarchy and conversion references

## Purpose and current findings

This document records the source review for product hierarchy and physical
conversion work. It deliberately separates official classification,
commodity-account relations, and technical processing coefficients. These are
related, but they are not interchangeable.

The November 2026 FAOSTAT Food Balances release covers 2010–2024 and reports
approximately 400 primary and derived products across 181 countries. The
project's 124 item codes are the codes observed in the downloaded profile;
they are not the complete FAO product universe.

### Product classification

FAO's Methods and Standards page states that the historical FAOSTAT Commodity
List (FCL) has been phased out as the central classification in the new
FAOSTAT Statistical Working System. The new system uses the UN Central Product
Classification (CPC) expanded for agriculture. The FAO description identifies
the expansion as additional detail below the five-digit CPC level, with
seven-character codes in the form `xxxxx.xx`.

Important boundaries:

- Do not interpret the existing broad numeric item-code bands in
  `food_balance_classification.py` as official hierarchy.
- Do not assume that a FAOSTAT Food Balances item code is itself a CPC code.
  An explicit, versioned correspondence is required.
- The agricultural CPC expansion covers crops, livestock and derived
  products. FAO's historical technical material treats fishery products in
  collaboration with the Fisheries and Aquaculture Division; fishery codes
  must not be forced into an agricultural CPC mapping without a source.
- Group totals and parent nodes are not additional commodities. They must be
  excluded when summing their child products.
- A hierarchy edge is not automatically a processing recipe or a conversion
  factor.

FAO's 2001 Food Balance Sheets Handbook remains useful for explaining the
commodity-tree concept and accounting logic. It describes primary and derived
commodities and the need to account for food products once only. It is
methodological background, not proof that its proposed group list is the
current 2026 item taxonomy.

### Conversion factors

FAO's publication *Technical Conversion Factors for Agricultural Commodities*
describes national technical factors and commodity trees. It distinguishes,
among other things, extraction rates, live weight, carcass weight and edible
offals. However, the publication explicitly states that its country data are
national annual averages for 1992–1996 and that the issue is provisional.

Consequently, this publication is a historical reference and a guide to factor
semantics. Its numeric values must not be applied as universal or current
coefficients to the 2010–2024 Food Balances series or to a 2027 scenario
without independent validation.

A factor is only usable when its product direction, units, geography, time
period and source are explicit. In particular:

- Extraction rate means processed output per originating input. A factor
  greater than 1 is possible where processing adds water or other ingredients.
- Primary-equivalent conversion is directional. If the extraction rate is
  output/input, the inverse is needed to convert processed output back to
  primary input equivalent.
- Carcass yield, edible fraction, milling rate, oil extraction and food
  composition are different factor types. They must not be mixed.
- Exact metric unit conversions (for example, kg to tonnes) are dimensional
  unit conversions, not product-processing factors.
- Country-specific or period-specific factors must not silently fall back to
  a global factor. A global factor is eligible only when it is explicitly
  recorded with geography code `*` and has validated status.
- Historical, provisional and scenario-assumption factors are retained for
  research but are not automatically applicable in calculations.

### New Food Balance Sheets methodology

FAO's note on the new FBS methodology states that the old single balancer
variable was removed. Missing components are estimated by dedicated modules,
and the balancing mechanism distributes imbalances across components subject
to constraints. Remaining unallocated amounts are reported as residuals.
Therefore, the project must not treat a residual as a measured physical flow
or assume that every account can be reconstructed by applying the old
single-balancer equation.

## Source register

| Source | What it supports | Limitation / use |
|---|---|---|
| [FAO Methods and Standards – Agriculture](https://www.fao.org/statistics/methods-and-standards/agriculture/en) | FCL status and replacement by CPC expanded for agriculture | Use to identify the classification framework; obtain and pin an actual versioned export before mapping data |
| [FAO CPC expanded for agriculture paper](https://www.fao.org/fileadmin/templates/ess/documents/apcas25/RAP-APCAS-14-04c-International-Classifications.pdf) | CPC extension structure and rationale | Historical technical paper; confirm current classification release and correspondence before production use |
| [FAO Food Balance Sheets Handbook, Chapter II](https://www.fao.org/4/X9892E/X9892e02.htm) | Commodity coverage, primary/derived concepts and supply/utilization definitions | 2001 methodology; background only, not a current code list |
| [FAO Technical Conversion Factors](https://www.fao.org/fileadmin/templates/ess/documents/methodology/tcf.pdf) | Factor definitions and country commodity trees | Values refer to 1992–1996; provisional historical reference, not a current global coefficient table |
| [FAO key differences in new and old FBS methodology](https://files-faostat.fao.org/production/FBS/Key%20differences%20between%20new%20and%20old%20FBS%20June2022%20.pdf) | Current-generation balancing, imputation and residual concepts | Methodology note from 2022; retain release/version provenance |
| [FAO Food Balances 2010–2024 release](https://www.fao.org/statistics/highlights-archive/highlights-detail/food-balance-sheets-2010-2024/en) | November 2026 release coverage and product count | Summary page; detailed item metadata must come from the downloadable release/reference files |

## Reference data contracts

Two templates are provided:

- `data/templates/faostat_product_relations.csv`
- `data/templates/faostat_conversion_factors.csv`

The relation catalog can record classification correspondences, hierarchy
edges, aggregate membership, primary-to-derived relations and by-products.
Both ends of every relation carry an explicit code-system identifier, so a
FAOSTAT item code cannot be silently confused with a CPC code.

The factor catalog records input and output quantities and units. The factor
is derived as:

`factor = output_quantity / input_quantity`

This makes the direction and dimensions explicit and avoids storing a
potentially inconsistent duplicate factor value. The row also records source
version, source URL, geographic scope, validity period and status.

Supported statuses:

- `validated`: reviewed and eligible for scoped calculations;
- `provisional`: retained for review, not eligible for automatic application;
- `historical_reference`: retained as historical evidence, not eligible for
  current calculations by default;
- `scenario_assumption`: explicit scenario input, not an observed technical
  coefficient.

An empty template is intentional. No hierarchy edges or numeric factors have
been inserted without a versioned source and an auditable mapping to the
FAOSTAT item codes in the downloaded release.

## Software safeguards

`wem2027.food_balance_references` provides loaders and validation for the
two catalogs.

- Required source identifiers, versions and URLs are checked.
- Invalid relation types, self-relations, duplicate relations and reversed
  validity periods are rejected.
- Conversion quantities and units must be present; quantities must be finite
  and positive.
- A conversion factor is computed from its input/output quantities.
- Selection requires an exact product-code pair, code systems, factor type,
  input/output units, year and geography. A matching country-specific factor
  takes precedence over an explicitly global factor.
- Only `validated` factors can be selected or applied. Multiple overlapping
  validated factors at the same scope are rejected as ambiguous.

This is a reference-data layer, not yet a full product-balance engine. It does
not infer a relation from a product name, calculate a commodity tree, or
aggregate observations.

## Next data acquisition and review tasks

1. Obtain the current CPC-expanded agricultural classification and the
   corresponding FAOSTAT Food Balances item-code mapping from an official
   FAO/Caliper export. Record the exact classification identifier, version,
   retrieval date and checksum.
2. Determine how aquatic products are classified in the relevant FAOSTAT
   domain; do not assume agricultural CPC coverage applies to fisheries.
3. Reconcile all item codes and labels in the November 2026 profile against
   the official reference. Keep unmatched codes visible.
4. Obtain current technical factors or national source data for the products
   and processing stages that actually occur in the 2026 release. Capture
   geography, reference period, direction, units, factor definition and
   evidence quality.
5. Review the factor catalog with domain experts before marking any factor
   `validated`.
6. Only then implement transformations and commodity aggregation, with
   explicit protection against double counting primary products, derived
   products, by-products and group totals.

## Validation

Unit tests cover empty templates, provenance requirements, self-relations,
factor direction, geography and year scope, historical/provisional exclusion,
invalid quantities and ambiguous overlapping factors.

The project CI must pass Ruff and pytest before this reference layer is merged.
