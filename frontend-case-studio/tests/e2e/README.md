# Exported browser journeys

Run npm run build followed by npm run test:e2e. The tests use the real production export and intercepted fictional v2 responses. They exercise credential entry, two-context conflicts, character and lesson editing, disclosure in preview, publication retry, keyboard navigation, focus return and layout. The desktop suite captures all eight approved Studio views in the ignored test-results directory. See ../service/ for the separate TLS, database, worker and fixture voice checks.
