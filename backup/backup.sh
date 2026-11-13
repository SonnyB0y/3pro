#!/usr/bin/env bash
# Natlig backup af PostgreSQL-databaserne (spritbeholdning og video).
# Dump -> pakkes -> krypteres (gpg, AES256) -> sendes til LAN 2 med rsync over SSH -> gamle backups slettes.
# Kør fra cron:  1 0 * * * /home/sorent/backup/backup.sh   (hver nat kl. 00:01)

set -euo pipefail
umask 077

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONF="${BACKUP_CONF:-$DIR/backup.conf}"
[ -r "$CONF" ] || { echo "Mangler konfigurationsfil: $CONF" >&2; exit 1; }
# shellcheck disable=SC1090
. "$CONF"

: "${DATABASES:?}" "${PG_USER:?}" "${PG_PASS:?}" "${PG_HOST:=localhost}"
: "${LOCAL_DIR:?}" "${GPG_PASSFILE:?}" "${REMOTE_USER:?}" "${REMOTE_HOST:?}"
: "${REMOTE_DIR:?}" "${SSH_KEY:?}" "${KEEP_DAYS:=14}" "${LOG:=$LOCAL_DIR/backup.log}"

mkdir -p "$LOCAL_DIR"
exec >>"$LOG" 2>&1
log() { echo "$(date '+%Y-%m-%d %H:%M:%S') $*"; }

# kun én backup ad gangen
exec 9>"$LOCAL_DIR/.lock"
flock -n 9 || { log "FEJL: backup kører allerede"; exit 1; }

STAMP="$(date +%Y-%m-%d_%H%M)"
WORK="$(mktemp -d "$LOCAL_DIR/.work.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT
FILE="sprit_backup_$STAMP.tar.gz.gpg"
SSH="ssh -i $SSH_KEY -o BatchMode=yes -o StrictHostKeyChecking=yes"

log "Start backup ($DATABASES)"

# 1) Dump hver database (PGPASSWORD sættes kun for pg_dump-kaldet)
for db in $DATABASES; do
    PGPASSWORD="$PG_PASS" pg_dump -h "$PG_HOST" -U "$PG_USER" -d "$db" -Fc -f "$WORK/$db.dump"
    log "Dump ok: $db ($(du -h "$WORK/$db.dump" | cut -f1))"
done

# 2) Pak og krypter
tar -C "$WORK" -czf - . | gpg --batch --yes --quiet --symmetric --cipher-algo AES256 \
    --passphrase-file "$GPG_PASSFILE" -o "$LOCAL_DIR/$FILE"
log "Krypteret: $FILE ($(du -h "$LOCAL_DIR/$FILE" | cut -f1))"

# 3) Send til LAN 2
rsync -e "$SSH" --chmod=F600 "$LOCAL_DIR/$FILE" "$REMOTE_USER@$REMOTE_HOST:$REMOTE_DIR/"
log "Sendt til $REMOTE_HOST:$REMOTE_DIR"

# 4) Slet gamle backups lokalt og på målet
find "$LOCAL_DIR" -maxdepth 1 -name 'sprit_backup_*.gpg' -mtime +"$KEEP_DAYS" -delete
$SSH "$REMOTE_USER@$REMOTE_HOST" \
    "find '$REMOTE_DIR' -maxdepth 1 -name 'sprit_backup_*.gpg' -mtime +$KEEP_DAYS -delete"
log "Færdig. Gamle backups (> $KEEP_DAYS dage) slettet"
