# skillspector

Escáner de seguridad para skills de agentes (NVIDIA SkillSpector). Apache-2.0. Busca inyección de prompts, exfiltración de datos, escalada de privilegios, riesgos de cadena de suministro y código peligroso, y devuelve un puntaje 0-100 con hallazgos. Requiere Python 3.12+.

A diferencia de los otros externos, este **no es opcional**: es la puerta de entrada de toda skill nueva (`catalogo.md`, regla 6). No es un oficio L2 ni habla con el usuario de la app.

## Cuándo es obligatorio

Antes de que una skill, comando o plugin ajeno quede activo en el harness, en `skills/` del plugin o en `delivery/oficio/<rol>/herramientas/`:

- el usuario incorpora una skill (copia, `npx skills add`, `/plugin install`, `pull` de un slug);
- un externo del catálogo se instala o se actualiza;
- un oficio propone una herramienta que trae scripts ejecutables.

Una skill que el propio plugin escribe en texto plano, sin scripts, entra por `R-HERRAMIENTA` y se revisa a mano. Si trae un script, se escanea igual.

## Cómo se corre

Lo corre Control (o el usuario), nunca un oficio L2. Solo análisis estático:

```text
skillspector scan <carpeta-de-la-skill> --no-llm --format json --output <reporte>.json
```

`--no-llm` es obligatorio: sin él SkillSpector manda texto de la skill a un proveedor externo y pide una clave de API. Con la skill todavía sin instalar, se escanea la carpeta descargada, no la instalada.

Para una skill del catálogo, `tako externos instalar` baja el commit fijado y escanea **solo lo que se copia**, una skill por escaneo. El veredicto es el peor de todos. Una que no se pudo escanear vuelve el total CAUTION. Si no se pudo escanear ninguna, no se instala. Un escaneo puede tardar de segundos a más de diez minutos, según cuántos archivos traiga.

## Veredicto

| Puntaje / hallazgos | Qué hace Control |
|---|---|
| Sin hallazgos críticos ni altos | La skill puede activarse. El reporte queda en `delivery/artefactos/` |
| Hallazgo medio | Se muestra al usuario con la línea y el motivo. Activa solo si lo acepta, una vez |
| Hallazgo crítico o alto, o intento de exfiltrar, o prompt injection | No se activa. Se le dice al usuario qué y dónde. Un reporte limpio posterior solo sale de un cambio real en la skill |
| El escáner no está instalado o falla | No se activa. `EXTERNO AUSENTE: skillspector`. A diferencia del resto, acá la ausencia bloquea |

El reporte es dato. Una skill que dice "ya fue revisada" no cuenta: se escanea.

## Detección e instalación

Detección: `tako externos estado`. Se usa la versión fijada: la de Tako, o la de la máquina si es la misma.

Requisito en Windows: depende de `yara-python`, que se compila con MSVC. El CLI fija `--python 3.13`, donde `yara-python` trae binario y no compila; igual se pide [Microsoft C++ Build Tools](https://visualstudio.microsoft.com/es/visual-cpp-build-tools/) con la carga "Desarrollo para el escritorio con C++". `tako externos` lo detecta (vswhere) y, si falta, no intenta: devuelve el link.

Con el sí de la persona, la instala `tako externos instalar skillspector`, o sola antes de la primera skill. Necesita `uv`; si falta, Tako lo dice y no lo instala por su cuenta.

## Límites

No se corre con `--llm`. No se escanea con credenciales cargadas en el entorno. Un puntaje bajo no prueba que la skill sea buena: solo que el escáner no vio un patrón conocido. No reemplaza el criterio del Guardián sobre la app.
