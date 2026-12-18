# ADR 0056: Generate the API contract from DRF

- Status: Accepted
- Date: 2026-12-10

## Context

Hand-written frontend types drift from DRF serializers. The live schema includes
routes with incomplete annotations, so generating types for the entire API
would hide gaps behind permissive declarations.

## Decision

Define the contract in DRF serializers and view annotations. Expand coverage
by route group in [the contract URLconf](../../backend/config/openapi_contract.py),
reusing the mounted routes. Keep the OpenAPI 3.1 snapshot visible in reviews.

Split request and response components in the snapshot so required response
fields can remain optional on input. The live schema still serves all routes
with shared components.

Describe field types, nullability, required fields and request alternatives
in OpenAPI. Keep business rules in Django and explain them in field help text.
For example, a premium tariff edit can require confirmation based on the
stored pricing mode. A schema validator sees only the submitted fields.

Hey API's TypeScript plugin gives components and operation inputs named
exports that fit the existing Axios helpers. Pin the generator version and
disable its second read/write split. Expose types through `frontend/src/types/api.ts`
and keep UI state and multipart handling in the frontend.

## Consequences

CI validates the schema and checks both generated outputs for drift. Endpoint
tests check actual responses and rejection cases. TypeScript cannot express
every constraint in the snapshot. For example, DRF and OpenAPI require exactly
one contract selector, while the frontend wrapper accepts a participant ID.

## Alternatives considered

- Maintaining YAML by hand would duplicate the serializer definitions.
- Generating an HTTP client would require migrating the existing request
  helpers, authentication and error handling. Only the types are needed.
