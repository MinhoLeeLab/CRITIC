# CRITIC

**Circular RNA Interaction and Transcript Isoform Catalog**

CRITIC integrates human and mouse circRNA isoform annotations,
mature sequences and interaction evidence through shared
back-splice junction identities.

Website: https://critic.minholee.net/

This repository contains the data integration, network analysis
and web application source code associated with CRITIC.
External datasets and a populated CRITIC database are not included.

## Code organization

- `db/`: catalog integration, identifier mapping, sequence reconstruction,
  evidence selection and candidate-network construction.
- `analysis/`: cross-evidence overlap analysis, degree-preserving
  randomization and statistical summaries.
- `web/`: FastAPI backend and React frontend.

## Dependencies

- Python 3.11
- PostgreSQL with the `pg_trgm` extension for database construction
- Node.js and npm for the frontend

Dependency specifications:
- Research code: `requirements.lock`
- Web backend: `web/backend/requirements.txt`
- Web frontend: `web/frontend/package.json`

## Contact

hambokk1219@dgu.ac.kr