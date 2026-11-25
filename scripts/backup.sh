#!/usr/bin/env bash
# Daily online snapshot of SQLite and the exhibit JPEGs referenced by it.
set -euo pipefail
umask 077

if [[ $# -ne 2 || $1 != /* || $2 != /* ]]; then
    echo "Usage: $0 /absolute/path/to/bot.db /absolute/path/to/backups" >&2
    exit 2
fi

database=$1
backup_dir=$2
seed_photos_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)/data/artifact_images"
mkdir -p "$backup_dir"
staging=$(mktemp -d "$backup_dir/.relic-XXXXXXXX")
trap 'rm -rf -- "$staging"' EXIT

(
    cd "$staging"
    sqlite3 -readonly "$database" -cmd '.timeout 10000' '.backup catalog.db'
    if [[ $(sqlite3 -readonly catalog.db 'PRAGMA integrity_check; PRAGMA foreign_key_check;') != ok ]]; then
        echo "SQLite backup failed integrity checks" >&2
        exit 1
    fi
    mkdir catalog.db.media
    sqlite3 -readonly catalog.db 'SELECT met_object_id FROM artifacts' |
        while IFS= read -r object_id; do
            photo="${database}.media/${object_id}.jpg"
            if [[ ! -f $photo ]]; then
                photo="$seed_photos_dir/${object_id}.jpg"
            fi
            if ! cp -- "$photo" catalog.db.media/; then
                rm -f -- "catalog.db.media/${object_id}.jpg"
                printf '%s\n' "$object_id" >> missing-media.txt
            fi
        done
)

name=relic-$(date -u +%Y%m%dT%H%M%SZ)-$$
mv -- "$staging" "$backup_dir/$name"

find "$backup_dir" -maxdepth 1 -type d -name 'relic-????????T??????Z-[0-9]*' |
    LC_ALL=C sort -r | tail -n +4 |
    while IFS= read -r expired; do
        rm -rf -- "$expired"
    done
echo "Backup saved to $backup_dir/$name"
