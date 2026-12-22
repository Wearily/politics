#!/usr/bin/env bash
# Save the pipeline's database to private storage, or load the newest copy.
#
#   tools/backup.sh save       writes politics-YYYY-MM-DD-HHMM.dump
#   tools/backup.sh restore    loads the newest file into DATABASE_URL, which must be empty
#
# Works with any S3-compatible storage. Needs the aws command line tool and:
#   DATABASE_URL, BACKUP_ENDPOINT, BACKUP_BUCKET, AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY
set -euo pipefail
for name in DATABASE_URL BACKUP_ENDPOINT BACKUP_BUCKET AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY; do
  if [ -z "${!name:-}" ]; then echo "$name is not set. See docs/6-backups.md." >&2; exit 1; fi
done
export AWS_DEFAULT_REGION="${AWS_DEFAULT_REGION:-us-east-1}"
s3() { aws --endpoint-url "$BACKUP_ENDPOINT" "$@"; }
file="$(mktemp)"
trap 'rm -f "$file"' EXIT

case "${1:-}" in
  save)
    pg_dump -Fc "$DATABASE_URL" > "$file"
    pg_restore --list "$file" > /dev/null          # a file that cannot be read back is no backup
    name="politics-$(date -u +%F-%H%M).dump"
    s3 s3 cp --only-show-errors "$file" "s3://$BACKUP_BUCKET/$name"
    echo "saved $name ($(du -h "$file" | cut -f1))"
    ;;
  restore)
    tables="$(psql "$DATABASE_URL" -Atc "select count(*) from pg_tables where schemaname = 'public'")"
    if [ "$tables" != 0 ]; then echo "That database already has $tables tables. Restore into an empty one." >&2; exit 1; fi
    name="$(s3 s3api list-objects-v2 --bucket "$BACKUP_BUCKET" --prefix politics- \
      --query 'sort_by(Contents, &LastModified)[-1].Key' --output text)"
    if [ -z "$name" ] || [ "$name" = None ]; then echo "No backup found in $BACKUP_BUCKET." >&2; exit 1; fi
    s3 s3 cp --only-show-errors "s3://$BACKUP_BUCKET/$name" "$file"
    pg_restore -j4 --no-owner --exit-on-error -d "$DATABASE_URL" "$file"
    echo "restored $name: $(psql "$DATABASE_URL" -Atc 'select count(*) from person') people"
    ;;
  *) echo "Usage: tools/backup.sh save|restore" >&2; exit 1 ;;
esac
