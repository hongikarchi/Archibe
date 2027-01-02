# What databases.py needs: psql of the server's version, Python with psycopg2.
FROM postgres:17.12-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-psycopg2 && rm -rf /var/lib/apt/lists/*
ENTRYPOINT []
