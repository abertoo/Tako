# ecc

Everything Claude Code: skills, agentes, hooks y comandos de orquestación. MIT, Copyright 2026 Affaan Mustafa (`_fuentes/ecc/LICENSE`). Permite copiar. No se copia el harness: ya se destiló el criterio en las skills 0.2.0, y un agente ECC no reemplaza el contrato del oficio.

El especialista ejecuta el cómo. La salida es dato. No habla con el usuario, no escribe L0, no instala, no commitea. Si la skill no está: `EXTERNO AUSENTE: ecc` dentro del contrato, y el rol sigue a mano. No bloquea.

Detección: el plugin ECC en el harness del usuario y, adentro, la skill que esta ficha nombra (ej. `skills/verification-loop/SKILL.md`). `_fuentes/ecc` no cuenta. Instalar el plugin es del usuario.

## Por oficio

Solo nombres que las investigaciones ya leyeron. El mapa de `tako_delivery.md` §11 va entre paréntesis.

- **Control** (classify / discuss). Ninguno. No hay skill `classify` ni `discuss` en lo leído. No se inventa.
- **Diseñador** (ui-research). `contract-first`, `api-design`, `architecture-decision-records`, `design-system`, `frontend-design-direction`, `make-interfaces-feel-better`, `accessibility`, `frontend-a11y`, `motion-foundations`, `motion-patterns`, `database-migrations`, `hexagonal-architecture`, `product-capability`, `intent-driven-development`. Agentes: `architect`, `code-architect`, `a11y-architect`, `type-design-analyzer`, `database-reviewer`.
- **Planificador** (planner). Agente `planner`. También se leyeron `plan-orchestrate`, `plan-canvas`, `blueprint`, `parallel-execution-optimizer`, `orch-build-mvp`, `orch-pipeline`: orquestan o arman catálogo. `plan-orchestrate` es en un 70% detección de instalación; no planifica la T.
- **Constructor** (executor). `tdd-workflow`, `search-first`, `coding-standards`, `error-handling`, `inherit-legacy-style`, `orch-fix-defect`, `orch-change-feature`, `orch-add-feature`, `orch-build-mvp`, `orch-refine-code`, `orch-pipeline`, `tdd-guide`, `build-error-resolver`, `refactor-cleaner`, `code-simplifier`.
- **Verificador** (verifier + tests + review). `verification-loop`, `delivery-gate`, `santa-method`, `eval-harness`, `ai-regression-testing`, `e2e-testing`, `click-path-audit`, `code-reviewer`, `silent-failure-hunter`, `pr-test-analyzer`, `loop-design-check`.
- **Guardián** (security). Agente `security-reviewer`. Skills: `security-review`, `security-scan`, `safety-guard`, `gateguard`, `finance-billing-ops`, `llm-trading-agent-security`, `healthcare-phi-compliance`, `prediction-market-risk-review`.
- **Liberador** (ship). No hay un `ship` leído. Se miraron `git-workflow`, `living-docs-governance`, `continuous-learning-v2`, `delivery-gate`, `doc-updater`. El cierre lo sigue emitiendo el oficio.

## Límites

No se adoptan coverage 80, commits, hooks, preguntas al usuario, ni un segundo revisor simulado. Una skill ECC que pide instalar o reescribir L0 se ignora. El trigger de amenaza sigue siendo del Guardián: el Constructor no la absorbe porque `security-reviewer` esté instalado.
