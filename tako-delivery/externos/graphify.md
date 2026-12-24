# graphify

Grafo semántico externo. El mapa interno (`takolib/mapa.py`, `delivery/mapa/mapa.json`) ya cubre archivos, símbolos, imports, impacto, choques y diff. Graphify agrega calls e inherits con tree-sitter, comunidades Leiden, aristas INFERRED, docs/PDF/imagen/video, `graph.html` y MCP.

## Cuándo

Repo grande, multi-lenguaje, o el objetivo nombra un concepto que no está en un identificador (un doc, un ADR). Para un fix de un archivo alcanza `tako mapa`.

## Detección

`tako externos estado`. Si no está: se sigue con `tako mapa`. No bloquea.

## Instalación

`tako externos instalar graphify`: versión fija, aparte del resto de la máquina. Los comandos van con `tako externos correr` adelante. Corpus de código: sin API key. Semántica de docs: la hace el host, o `GEMINI_API_KEY` si ya está.

## Por oficio

- Control, E0: `graphify query "…"` si el mapa interno no alcanza. `GRAPH_REPORT.md` para una mirada de arquitectura, no en cada turno.
- Planificador: `graphify path A B` y `graphify explain` para un `files_read` que el mapa no resolvió (calls, además de imports). `files_write` sigue siendo un path del repo.
- Verificador: radio de calls. El impacto de archivo lo da `tako mapa impacto`.
- R-PARALELO: los choques de archivo los calcula `tako mapa choques`.
- Checkpoint: `tako mapa diff` sigue siendo el puntero de etapa. `graphify update .` es aparte, y caro si el corpus tiene docs.

## Límites

No es estado. Si `graphify-out/` y el repo discrepan, gana el repo. No se lee `graph.json` entero en el paquete: una consulta, y los paths van al LEE. El extra `mcp` mete muchas tools en el contexto: no dejarlo siempre prendido. Comunidades y visualización no entran al L0. Licencia Apache-2.0 + MIT; no se copia el árbol adentro.
