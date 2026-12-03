# Run from the project root (the folder that contains docker-compose.yml and sql\).
# Runs the 5 OLAP queries with timing and saves everything to results\olap_run1.txt
New-Item -ItemType Directory -Force results | Out-Null
docker exec -i dw_postgres psql -U dw -d dw -c "\timing on" -f /sql/05_olap_queries.sql 2>&1 | Out-File -Encoding utf8 results\olap_run1.txt
Write-Host "Done. Open results\olap_run1.txt, or attach it to the chat."
