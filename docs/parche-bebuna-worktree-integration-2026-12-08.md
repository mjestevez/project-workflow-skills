# Parche propuesto: `web/tools/worktree-integration.sh` de Bebuna (contrato `## Integration` v2)

Fase 5 de `propuesta-endurecimiento-contrato-2026-12-08.md`. Se aplica en el repositorio de Bebuna, en una feature
normal. **No** se ha tocado la VM ni el proyecto vivo: el script de referencia se leyó en solo lectura desde
`/var/lib/workflow-board/bebuna/branch-*/checkout/web/tools/`.

## Qué cambia y por qué

| Cambio | Hallazgo |
|---|---|
| Estado en `$WORKFLOW_INTEGRATION_STATE` (`.git/project-workflow-board/env/<id>`), no en `${TMPDIR:-/tmp}`; con un repliegue a `$XDG_STATE_HOME` si se ejecuta fuera del tablero | H-D7, H-D8: un reinicio borraba `compose.env` y `stop` ya no sabía qué parar |
| Nombre de proyecto de `$WORKFLOW_INTEGRATION_PROJECT` (el workflow lo calcula con `project: bebuna-live-{worktree}`, el mismo nombre que hoy) | H-D5: la poda solo toca el prefijo `bebuna-live-` |
| `start` síncrono: ya no lanza `prepare` con `nohup` en segundo plano. El workflow lo ejecuta en su propio grupo de procesos con un plazo total y hace `killpg` al vencer, así que no queda un huérfano con el lock | H-D2, H-D3, H-D4 |
| `flock -w 900` en `prepare` y `flock -w 120` en `stop`, en vez de `flock -n` (que salía con 0 sin hacer nada y el preflight lo tomaba por éxito) | H-D3 |
| No recrear `tomcat`/`web` si ya están sanos y el WAR no cambió (`--force-recreate` solo si cambió el WAR o no responde `health`) | H-D6 |
| `stop` exige `WORKFLOW_BOARD_ENV_OWNER=1` y hace `down -v --remove-orphans` por nombre de proyecto, aunque falte `compose.env` | H-D1, H-D7 |
| Puerto HTTPS: el reservado por el tablero (`$WORKFLOW_INTEGRATION_PORT`, con fichero de lease); Tomcat sigue con un puerto libre propio | TOCTOU entre worktrees |

## Entrada de `ENVIRONMENT.md` (v2)

```markdown
- `backend-aislado` — platform: linux — start: `bash web/tools/worktree-integration.sh start` — health: `bash web/tools/worktree-integration.sh health` — stop: `bash web/tools/worktree-integration.sh stop` — start_timeout: 900 — health_interval: 5 — health_failures: 2 — logs: `bash web/tools/worktree-integration.sh logs` — project: `bebuna-live-{worktree}`
```

`start_timeout: 900` cubre la primera compilación (npm ci + build + bootWar) en la VM; las siguientes tardan
~75 s. Con el ENVIRONMENT.md actual (sin campos v2) también funciona: plazo 600 s y poda por el prefijo por defecto.

## Script propuesto

```bash
#!/usr/bin/env bash
set -euo pipefail
umask 077

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)
worktree=$(printf '%s' "$root" | sha256sum | cut -c1-24)
# The board passes the project and a state folder outside /tmp; outside the board, keep the same name and a
# persistent folder.
project="${WORKFLOW_INTEGRATION_PROJECT:-bebuna-live-$worktree}"
state="${WORKFLOW_INTEGRATION_STATE:-${XDG_STATE_HOME:-$HOME/.local/state}/bebuna-live/$worktree}"

unset WEB_TEST_DB_ROOT_PASSWORD WEB_TEST_DB_PASSWORD WEB_TEST_SYNC_KEY
unset WEB_TEST_DB_PORT WEB_TEST_HTTPS_PORT WEB_TEST_TOMCAT_PORT WEB_TEST_ORIGIN WEB_TEST_DB_ADDRESS
export WEB_TEST_ROOT="$root/web"
export WEB_TEST_BACKEND_ROOT="$root/backend"
export WEB_TEST_KEYRING="$state/keyring.json"
export WEB_TEST_WORKTREE_STATE="$state"

compose() {
    docker compose --project-name "$project" --env-file "$state/compose.env" \
        -f "$WEB_TEST_ROOT/tools/web-test.compose.yml" \
        -f "$WEB_TEST_ROOT/tools/web-test.worktree.yml" "$@"
}

healthy() {
    [[ -s "$state/compose.env" ]] || return 1
    source "$state/compose.env"
    local cert
    cert=$(mktemp "$state/root.XXXXXX")
    compose cp web:/data/caddy/pki/authorities/local/root.crt "$cert" >/dev/null 2>&1 || { unlink "$cert"; return 1; }
    curl --fail --silent --max-time 8 --cacert "$cert" --output /dev/null "$WEB_TEST_ORIGIN/api/v1/auth/csrf"
    local code=$?
    unlink "$cert"
    return $code
}

case "${1:-}" in
    start)
        # Synchronous: the workflow owns the deadline and kills this whole process group when it expires.
        mkdir -p "$state"
        exec 9>"$state/lock"
        flock -w 900 9 || { echo "lock held for 900 s by another start" >&2; exit 75; }
        if [[ ! -x "$WEB_TEST_ROOT/node_modules/.bin/vite" ]]; then
            npm --prefix "$WEB_TEST_ROOT" ci
        fi
        if [[ ! -f "$WEB_TEST_ROOT/dist/index.html" ]]; then
            npm --prefix "$WEB_TEST_ROOT" run build
        fi
        war="$WEB_TEST_BACKEND_ROOT/build/libs/ROOT.war"
        if [[ ! -f "$war" ]]; then
            (cd "$WEB_TEST_BACKEND_ROOT" && ./gradlew bootWar --console=plain -Pkotlin.daemon.jvmargs=-Xmx1536m --max-workers=2)
        fi
        if [[ ! -s "$state/compose.env" ]]; then
            https_port="${WORKFLOW_INTEGRATION_PORT:-}"
            read -r free_https tomcat_port < <(python3 - <<'PYTHON'
import socket

with socket.socket() as https, socket.socket() as tomcat:
    https.bind(("127.0.0.1", 0))
    tomcat.bind(("127.0.0.1", 0))
    print(https.getsockname()[1], tomcat.getsockname()[1])
PYTHON
            )
            https_port="${https_port:-$free_https}"
            {
                printf 'WEB_TEST_DB_ROOT_PASSWORD=%s\n' "$(openssl rand -hex 32)"
                printf 'WEB_TEST_DB_PASSWORD=%s\n' "$(openssl rand -hex 32)"
                printf 'WEB_TEST_SYNC_KEY=%s\n' "$(openssl rand -base64 32)"
                printf 'WEB_TEST_DB_PORT=0\nWEB_TEST_HTTPS_PORT=%s\n' "$https_port"
                printf 'WEB_TEST_TOMCAT_PORT=%s\n' "$tomcat_port"
                printf 'WEB_TEST_ORIGIN=https://127.0.0.1:%s\n' "$https_port"
            } > "$state/compose.env.new"
            printf '{"activeKeyId":"isolated-web-v1","keys":{"isolated-web-v1":"%s"}}\n' \
                "$(openssl rand -base64 32)" > "$WEB_TEST_KEYRING"
            mv "$state/compose.env.new" "$state/compose.env"
        fi
        source "$state/compose.env"
        war_sum=$(sha256sum "$war" | cut -c1-64)
        # Healthy and built from the same WAR: nothing to recreate.
        if [[ "$(cat "$state/war.sha256" 2>/dev/null)" == "$war_sum" ]] && healthy; then
            echo "already healthy"
            exit 0
        fi
        sed -e "s/port=\"8080\" address=\"0.0.0.0\"/port=\"$WEB_TEST_TOMCAT_PORT\" address=\"127.0.0.1\"/" \
            "$WEB_TEST_ROOT/ops/tomcat-proxy.xml" > "$state/server.xml"
        sed -e "s|^https://{\$BEBUNA_WEB_HOST} {|$WEB_TEST_ORIGIN {\n    bind 127.0.0.1|" \
            -e "s|reverse_proxy tomcat:8080|reverse_proxy 127.0.0.1:$WEB_TEST_TOMCAT_PORT|" \
            "$WEB_TEST_ROOT/ops/Caddyfile" > "$state/Caddyfile"
        compose config --quiet
        compose up -d --wait --wait-timeout 35 database
        WEB_TEST_DB_ADDRESS=$(compose port database 3306)
        export WEB_TEST_DB_ADDRESS
        migration_dir=$(mktemp -d "$state/migration.XXXXXX")
        trap 'find "$migration_dir" -depth -delete' EXIT
        (
            cd "$migration_dir"
            jar -xf "$war"
            DB_URL="jdbc:mariadb://$WEB_TEST_DB_ADDRESS/bebuna_web_test" \
                DB_MIGRATION_USERNAME=bebuna_web_test DB_MIGRATION_PASSWORD="$WEB_TEST_DB_PASSWORD" \
                java -Xmx256m -cp 'WEB-INF/classes:WEB-INF/lib/*' \
                com.bebuna.backend.operations.MigrationCommand migrate
        )
        if [[ "$(cat "$state/war.sha256" 2>/dev/null)" == "$war_sum" ]]; then
            compose up -d tomcat web
        else
            compose up -d --force-recreate tomcat web
        fi
        printf '%s\n' "$war_sum" > "$state/war.sha256"
        ;;
    health)
        healthy
        ;;
    origin)
        source "$state/compose.env"
        printf '%s\n' "$WEB_TEST_ORIGIN"
        ;;
    logs)
        tail -n 80 "$state/start.log" 2>/dev/null || true
        [[ -s "$state/compose.env" ]] && compose logs --no-color --tail 40 tomcat web 2>/dev/null || true
        ;;
    stop)
        # Only the board stops the backend: agents keep it up for the next role.
        if [[ "${WORKFLOW_BOARD_ENV_OWNER:-}" != 1 ]]; then
            echo "Only the feature board stops this backend (WORKFLOW_BOARD_ENV_OWNER=1)." >&2
            exit 77
        fi
        mkdir -p "$state"
        exec 9>"$state/lock"
        flock -w 120 9 || { echo "lock held for 120 s" >&2; exit 75; }
        # By project name, so it works without compose.env too (state lost, VM rebooted).
        docker compose --project-name "$project" down -v --remove-orphans
        rm -f "$state/compose.env" "$state/war.sha256"
        ;;
    *)
        echo "Uso: $0 {start|health|origin|logs|stop}" >&2
        exit 2
        ;;
esac
```

## Notas de aplicación

- `stop` sin `compose.env`: `docker compose --project-name … down` basta para parar y borrar contenedores, redes y
  volúmenes con la etiqueta del proyecto, aunque no tenga los ficheros Compose.
- `rm -f compose.env` al parar: el siguiente `start` genera credenciales nuevas para la base de datos recién creada
  (con `down -v` el volumen ya no existe).
- El texto de `## Integration` en el ENVIRONMENT.md de Bebuna que dice «el preflight inicia la compilación en
  segundo plano» debe cambiar a «el arranque compila de forma síncrona dentro de `start_timeout`; si vence, el
  tablero mata el arranque, lo reintenta una vez y, si vuelve a vencer, bloquea la tarea con la cola de `start.log`».
- El estado antiguo en `/tmp/bebuna-live-<uid>/<id>` se puede borrar tras desplegar; los proyectos `bebuna-live-*`
  sin worktree los poda el tablero pasados 10 minutos sin contenedores.
