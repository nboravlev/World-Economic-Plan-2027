# Data policy and provenance

## Evidence classes

Every input record must be assigned one of these classes:

- `observed`: directly reported by a statistical source.
- `estimated`: derived from observations using a documented method.
- `scenario_assumption`: an explicit normative or scenario parameter.
- `synthetic_demo`: invented solely for software tests or interface demonstrations.

Never merge these classes without retaining the class label at record level.

## Required metadata

At minimum, store:
- variable and value;
- unit and unit denominator (for example, tonnes/year);
- geography and geographic identifier;
- reference period;
- evidence class;
- source organization, dataset/table and URL or persistent identifier;
- access/publication date where available;
- transformation or calculation;
- uncertainty/quality note;
- responsible version of the model input.

## Source hierarchy

Prefer primary and harmonized sources, documenting differences rather than silently selecting whichever number is convenient. Candidate providers include UN Statistics Division, UN DESA, FAO, WHO/UNICEF JMP, World Bank, IEA, ILOSTAT, UNIDO, UNCTAD and national statistical offices.

The presence of an institution in this list does not mean a dataset has already been retrieved or validated.

## Units and transformations

Use explicit units, preferably SI or well-defined sector standards. Store raw source values unchanged alongside normalized values. Document conversion factors and avoid false precision.

## Missing values

Missing is not zero. Do not impute silently. Record imputation method, uncertainty and sensitivity. If coverage is insufficient for a global conclusion, state that limitation.

## Synthetic data

Synthetic examples must be visibly labelled in filenames, metadata, documentation and UI. They may validate code paths but cannot support claims about actual world production, demand, cost or feasibility.
