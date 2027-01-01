# Migration notes

## Delivered in this package
- Next.js App Router + React + TypeScript + Tailwind CSS frontend entry point.
- Live dashboard cards backed by the existing FastAPI dashboard endpoint.
- Next.js rewrites for `/api/*`, `/legacy`, `/static/*`, and public client response routes.
- Existing FastAPI backend and business logic retained without replacing analyzer/PDF/seed/domain behavior.
- SQLAlchemy database URL normalization and PostgreSQL (`psycopg`) / MySQL (`PyMySQL`) drivers.
- Docker Compose development stack with PostgreSQL 16.
- Existing frontend remains available at `/legacy` to protect feature parity during UI conversion.

## Remaining work for a literal full React migration
The legacy frontend still owns the complete detailed project screens and interactions. Converting every view and interaction into React components is a separate substantial task. This package deliberately keeps that UI intact rather than claiming that a React rewrite is complete. The React dashboard is the new entry point; “Open workspace” launches the retained full-featured UI.
