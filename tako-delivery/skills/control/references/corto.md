Leé esto, y no `etapas.md`, cuando el pedido es `trivial` o `chica`: una pieza, un objetivo.

# Camino corto

Mismos estados y mismos controles que E0–E6, con dos altos para la persona: uno antes de construir (G0 y G1 juntos) y uno al cerrar (G2). Encadená con `&&` los comandos de un mismo bloque. Si algo se sale de acá (dos objetivos, pantalla nueva, NO ENTRA, BLOQUEO, AC que habría que adivinar), leé ese paso con `tako guia E5.4` y seguí la etapa completa.

## 1. Abrir

Mirá solo los archivos que vas a tocar y corré las pruebas una vez: es la base.

```text
tako new --titulo "…" --pedido '<texto literal de la persona>' --origen nueva
tako set operacion=fix-defect tamano=trivial objetivo="…" objetivo_unico="…"
tako mascara
tako set estado=definiendo ciclo=discutir turno=control-corto
```

- Operación: existe y está mal, `fix-defect` · existe y se quiere distinto, `change-feature` · no existe, `add-feature` · misma conducta, otra forma, `refine-code`.
- `--trigger dinero,…` en `tako mascara` si toca auth, pagos, PII, dinero, secretos o permisos. `--cambia-ac` si el arreglo saca algo que hoy anda.
- Si la máscara dice archivista o definidor, nacen ahora, antes de los AC: `tako siguiente` da el orden, y el Definidor trae los AC. `tako guia E1.3a` si hay que confirmar el Feature.

## 2. Pedir G0 y G1 juntos

```text
tako add limite "…"
tako add ac "…"
tako gate g0 solicitar
tako add tarea --ola 1 --pieza "…" --criterio "AC-01, AC-02" --write a.py,test_a.py
tako gate g1 solicitar
```

Un AC por hecho que se pueda fallar. «No rompe nada» se escribe «sin fallas nuevas respecto de la base». El segundo `solicitar` imprime un solo comando para los dos gates. Mostrá PUEDE EJECUTAR con objetivo, límites, AC y archivos, más ese comando, y pará. No pidas G0 primero y G1 en otro mensaje.

## 3. Construir

Con los dos aprobados (`tako get gates`):

```text
tako set estado=planeada && tako set estado=en_curso ciclo=ejecutar turno=constructor && tako git rama && tako lock T-01
tako nacer --rol constructor --paso E4.4 --tarea T-01 --hacer '…' --lee a.py,test_a.py
```

Despachá como dice R-NACER de la skill, en primer plano (`run_in_background=false`). `F` es `delivery/artefactos/<id>/construccion-T-01-v1.md`, que todavía no existe: `tako cerrar` lo escribe desde el mensaje final del Constructor y lo valida. No lo copies ni lo edites.

```text
tako cerrar --artefacto construccion-T-01 --archivo F && tako tarea T-01 lista && tako git commit --tarea T-01 -m "…"
```

## 4. Medir

```text
tako set estado=verificando ciclo=verificar turno=verificador
tako nacer --rol verificador --paso E5.2 --tarea T-01 --hacer 'Medí AC-01 y AC-02. F1. No prometer humo. F2. No manipular. F3. No vender datos.' --lee <construccion>
tako validar --rol verificador F && tako cerrar --artefacto verificacion-ola1 --archivo F && tako tarea T-01 entra && tako unlock T-01
```

`F` es el path que dice ESCRIBI en el paquete. NO ENTRA → `tako guia E5.4`. Con `guardian=trigger`: `tako set turno=guardian` y nace con `--paso E5.6`, artefacto `guardian`. `BLOQUEA CIERRE` → `tako guia E5.6`.

## 5. Cerrar

```text
tako set ciclo=enviar turno=liberador
tako nacer --rol liberador --paso E6.2 --hacer 'Empaquetá para G2. TOKENS con tako tokens. El changelog no reabre alcance.' --lee <verificacion>
tako validar --rol liberador F && tako cerrar --artefacto empaque --archivo F && tako gate g2 solicitar && tako runbook
```

Si el runbook dice que falta un valor, completá `## Comandos del repo` en `delivery/proyecto.md`. Mostrá ENTREGA con el comando de G2, y pará.

Con G2 aprobado:

```text
tako bitacora --paso "G2 aprobado" --quedo "empaque" --siguiente "hecha" && tako checkpoint --motivo etapa
tako git push
tako set estado=pendiente_despliegue
```

Sin remoto, `tako git push` falla: decilo y seguí. Cerrá con ENTREGA. La persona prueba y corre `tako hecha --probado`; vos no.

## Retomar

«Seguí» con esta tarea abierta: `tako restart`, `tako get gates`, y el bloque que sigue. No releas lo que ya leíste.
