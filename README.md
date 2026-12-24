# Tako

Tako Delivery: un plugin para Claude Code (y Codex CLI) que ordena el trabajo de software en expedientes con tres gates de aprobación, oficios especializados, medición independiente y rastro en Jira.

Versión: `0.4.0-rc.29`.

## Instalar en Claude Code

Requiere Claude Code 2.1 o posterior y Python 3.10 o posterior en el PATH.

```text
claude plugin marketplace add abertoo/Tako
claude plugin install tako-delivery@tako --scope user
```

Reiniciá Claude Code. En el primer repo donde pidas trabajo, Tako ofrece el alta (también con `/tako-delivery:dev-arranque`). El alta pide la conexión a Jira por variables de entorno: `JIRA_URL`, `JIRA_EMAIL` y `JIRA_API_TOKEN`.

Actualizar:

```text
claude plugin marketplace update tako
claude plugin update tako-delivery@tako
```

Desinstalar:

```text
claude plugin uninstall tako-delivery@tako
claude plugin marketplace remove tako
```

Codex CLI, uso diario, Jira, hooks, migración desde 0.3.2 y recuperación: [tako-delivery/README.md](tako-delivery/README.md).
