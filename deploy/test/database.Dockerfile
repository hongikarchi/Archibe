# Stands in for RDS: PostgreSQL 17.12 with pgvector 0.8.6. The pgvector project's own images carry older 17.x servers,
# so only its compiled extension is taken from them (same major version, same Debian release).
FROM pgvector/pgvector:0.8.6-pg17 AS vector

FROM postgres:17.12-bookworm
COPY --from=vector /usr/lib/postgresql/17/lib/vector.so /usr/lib/postgresql/17/lib/
COPY --from=vector /usr/share/postgresql/17/extension/vector* /usr/share/postgresql/17/extension/
# On RDS the admin, who is no superuser, may create this extension. `trusted` is the local equivalent.
RUN echo "trusted = true" >> /usr/share/postgresql/17/extension/vector.control
